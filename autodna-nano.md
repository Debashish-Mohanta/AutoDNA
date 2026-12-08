# AutoDNA-Nano — Rev A (Nov 2026)

Benchtop 3-axis robot for automated magnetic-bead gDNA extraction (4 cultured-cell / organoid samples), manual nanopore library prep, MinION Mk1D sequencing.

- Blueprint doc: https://claude.ai/artifact/K7hNQvNbC3L7MAPTHGXtaj
- Package: autodna-nano.zip (OpenSCAD parts P01–P09 + machined M01/M02, STLs, Klipper printer.cfg, Python orchestrator with --sim mode)

Key Rev A decisions
- Frame 560 x 360 x 520 mm, 2020 extrusion; six SBS slots (S1 waste, S2 thermo-magnetic samples, S3 cold eluates, S4 wide-bore tips, S5 12-ch reservoir, S6 standard tips); MinION on dry-zone shelf behind a splash wall (X > 432).
- Air-displacement pipette: 1 mL gastight syringe on NEMA17 + T8x2 lead screw, SLA tip cone for 1000 uL tips, MPRLS pressure sensor (Rev B checks).
- Electronics: BTT Octopus Pro + 6x TMC2209 (Klipper), Raspberry Pi 5 (Moonraker + orchestrator), separate GPU host for MinKNOW/dorado.
- Thermal: 40 W cartridge in 6061 block (lysis 56 C, elution 37 C, 85 C hardware cut-off); TEC1-12706 cold block at 6 C.
- Dirty tips route through a transit lane (Y = 120) at safe Z 140, never over open tubes.
- Protocol volumes are a TEMPLATE until the bead kit is chosen in Phase 0.
- Kit fit: NBD114.24 needs 1 ug/sample at <=4 barcodes; RBK114.24 needs 200 ng — default for small organoid harvests.
- Sim dry run: 59 tips, ~78 min per 4-sample batch.
