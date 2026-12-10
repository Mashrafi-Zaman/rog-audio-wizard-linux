"""Run pure-math routines from ICEsoundAPO64.dll inside the Unicorn x86-64 emulator."""
import struct
import pefile
from unicorn import Uc, UC_ARCH_X86, UC_MODE_64, UC_HOOK_MEM_UNMAPPED, UC_HOOK_CODE, UcError
from unicorn.x86_const import *

import os
DLL = os.environ.get("ICESOUND_DLL", "ICEsoundAPO64.dll")
STACK, STACK_SZ = 0x7FF000000000, 0x100000
SCRATCH = 0x7FE000000000
RET_ADDR = 0x7FD000000000


class APO:
    def __init__(self):
        pe = pefile.PE(DLL)
        self.base = pe.OPTIONAL_HEADER.ImageBase
        size = (pe.OPTIONAL_HEADER.SizeOfImage + 0xFFF) & ~0xFFF
        self.mu = Uc(UC_ARCH_X86, UC_MODE_64)
        self.mu.mem_map(self.base, size)
        self.mu.mem_write(self.base, pe.get_memory_mapped_image()[:size])
        self.mu.mem_map(STACK, STACK_SZ)
        self.mu.mem_map(SCRATCH, 0x100000)
        self.mu.mem_map(RET_ADDR, 0x1000)
        self.mu.mem_write(RET_ADDR, b"\xf4")  # hlt
        # GS segment (TEB) for any stack-cookie / TLS access
        self.mu.mem_map(0x7FC000000000, 0x10000)
        self.mu.msr_write(0xC0000101, 0x7FC000000000)

        # stub every import: IAT entry -> STUB + 16*i, each stub is "ret"; record names
        self.STUB = 0x7FB000000000
        self.mu.mem_map(self.STUB, 0x10000)
        self.stub_names = {}
        i = 0
        for e in pe.DIRECTORY_ENTRY_IMPORT:
            for imp in e.imports:
                addr = self.STUB + 16 * i
                self.mu.mem_write(addr, b"\xc3")  # ret (rax set by hook)
                self.mu.mem_write(imp.address, struct.pack("<Q", addr))
                self.stub_names[addr] = (e.dll.decode(), (imp.name or b"?").decode())
                i += 1
        self.import_log = []

        self.HEAP = 0x7F0000000000
        self.mu.mem_map(self.HEAP, 0x20000000)
        self.heap_top = self.HEAP + 0x1000
        self.sizes = {}

        def alloc(n, zero=True):
            n = max(16, (n + 15) & ~15)
            p = self.heap_top
            self.heap_top += n + 16
            self.mu.mem_write(p, b"\0" * n)
            self.sizes[p] = n
            return p
        self.alloc = alloc

        def stub_hook(uc, addr, size, ud):
            if addr not in self.stub_names:
                return
            rsp = uc.reg_read(UC_X86_REG_RSP)
            ret = struct.unpack("<Q", uc.mem_read(rsp, 8))[0]
            name = self.stub_names[addr][1]
            rcx, rdx, r8, r9 = (uc.reg_read(r) for r in (UC_X86_REG_RCX, UC_X86_REG_RDX, UC_X86_REG_R8, UC_X86_REG_R9))
            rax = 0
            if name in ("HeapAlloc",):
                rax = alloc(r8)
            elif name in ("CoTaskMemAlloc", "malloc"):
                rax = alloc(rcx)
            elif name == "LocalAlloc":
                rax = alloc(rdx)
            elif name == "AERT_Allocate":
                p = alloc(rcx)
                uc.mem_write(rdx, struct.pack("<Q", p))
                rax = 0
            elif name in ("HeapReAlloc", "CoTaskMemRealloc"):
                old, n = (r8, r9) if name == "HeapReAlloc" else (rcx, rdx)
                p = alloc(n)
                if old in self.sizes:
                    uc.mem_write(p, bytes(uc.mem_read(old, min(n, self.sizes[old]))))
                rax = p
            elif name == "HeapSize":
                rax = self.sizes.get(r8, 0)
            elif name in ("GetProcessHeap", "HeapFree", "LocalFree"):
                rax = 1
            elif name in ("FlsAlloc", "TlsAlloc"):
                rax = 1
            uc.reg_write(UC_X86_REG_RAX, rax)
            self.import_log.append((name, hex(ret)))
        self.mu.hook_add(UC_HOOK_CODE, stub_hook, begin=self.STUB, end=self.STUB + 0x10000)

        def unmapped(uc, access, addr, size, value, ud):
            rip = uc.reg_read(UC_X86_REG_RIP)
            print("unmapped access %#x at rip %#x" % (addr, rip))
            return False
        self.mu.hook_add(UC_HOOK_MEM_UNMAPPED, unmapped)

    def call(self, addr, int_args=(), float_args=None, stack_args=()):
        """MS x64 ABI: first four args in rcx/rdx/r8/r9 or xmm0-3 (by position), rest on stack."""
        mu = self.mu
        rsp = STACK + STACK_SZ - 0x1000
        rsp &= ~0xF
        # layout: [ret][shadow 0x20][arg5][arg6]...
        frame = struct.pack("<Q", RET_ADDR) + b"\0" * 0x20
        for a in stack_args:
            frame += a if isinstance(a, bytes) else struct.pack("<Q", a)
        rsp -= len(frame)
        rsp &= ~0xF
        rsp -= 8  # so that rsp+8 is 16-aligned like after a call
        mu.mem_write(rsp, frame)
        regs = [UC_X86_REG_RCX, UC_X86_REG_RDX, UC_X86_REG_R8, UC_X86_REG_R9]
        for i, v in enumerate(int_args):
            if v is not None:
                mu.reg_write(regs[i], v)
        if float_args:
            xr = [UC_X86_REG_XMM0, UC_X86_REG_XMM1, UC_X86_REG_XMM2, UC_X86_REG_XMM3]
            for i, v in enumerate(float_args):
                if v is not None:
                    mu.reg_write(xr[i], struct.unpack("<I", struct.pack("<f", v))[0])
        mu.reg_write(UC_X86_REG_RSP, rsp)
        mu.emu_start(addr, RET_ADDR, count=50_000_000)
        return mu.reg_read(UC_X86_REG_RAX)

    def f32(self, addr):
        return struct.unpack("<f", self.mu.mem_read(addr, 4))[0]


def f32b(v):
    return struct.pack("<f", v) + b"\0\0\0\0"


def design(apo, typ, freq, gain, q, fs=48000.0):
    """ICEsound biquad designer at 0x180003a00 -> (b0, b1, b2, a1, a2) as returned."""
    outs = [SCRATCH + 0x100 + 8 * i for i in range(5)]
    for o in outs:
        apo.mu.mem_write(o, b"\0" * 8)
    # arg5 = fs (float), arg6..arg10 = output pointers
    apo.call(0x180003A00, int_args=(typ,), float_args=(None, freq, gain, q),
             stack_args=[f32b(fs)] + outs)
    a6, a7, a8, a9, a10 = [apo.f32(o) for o in outs]
    return dict(arg6=a6, arg7=a7, arg8=a8, arg9=a9, arg10=a10)


if __name__ == "__main__":
    apo = APO()
    for t in range(8):
        try:
            print(t, design(apo, t, 1000.0, 2.0, 0.7))
        except UcError as e:
            print(t, "error", e)
