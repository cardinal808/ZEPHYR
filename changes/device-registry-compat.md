### No more Home Assistant deprecation warnings about the device registry

The repair step for the off-grid socket switch and renaming an appliance used device-registry calls that Home Assistant has deprecated since 2026.8 (they stop working in 2027.8 and 2027.10). They now use the new calls where Home Assistant has them, and the old ones only on older versions.
