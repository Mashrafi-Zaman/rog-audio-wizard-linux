# Rebuild the LADSPA plugin (a prebuilt x86_64 copy is in lib/)
CFLAGS ?= -O2
lib/ice_wizard.so: src/ice_wizard.c src/ice_tables.h src/ladspa_min.h
	mkdir -p lib
	$(CC) $(CFLAGS) -ffp-contract=off -fno-fast-math -fPIC -shared -Wall -o $@ src/ice_wizard.c -lm
