// P05  Cold-block housing — SBS footprint, print PETG (not near heat).
// Insulating shell around M02; open floor for heatsink airflow; condensation
// drain groove. Target 4-8 degC at 22 degC ambient (dT ~ 15-18 K is within a
// TEC1-12706's range with a decent 40x40x20 sink; verify in Phase 3).
include <params.scad>;
use <m02_cold_block.scad>;
H = 62;  sink = 42;  sink_h = 20; fan_h = 10;
module cold_housing() {
    bx = (sbs_L-cold_L)/2;  by = (sbs_W-cold_W)/2;
    zb = fan_h + sink_h + tec_t;   // cold block sits on TEC on sink on fan
    difference() {
        rcube([sbs_L, sbs_W, H], 4);
        translate([bx-1.5, by-1.5, zb]) cube([cold_L+3, cold_W+3, H]);             // block pocket (foam-lined)
        translate([sbs_L/2-sink/2, sbs_W/2-sink/2, -1]) cube([sink, sink, zb+1]);  // sink + fan + TEC
        translate([sbs_L/2-tec/2-0.5, sbs_W/2-tec/2-0.5, zb-tec_t]) cube([tec+1, tec+1, tec_t+1]);
        for (s=[-1,1]) translate([sbs_L/2 + s*(sink/2+10) - 6, -1, 4]) cube([12, sbs_W+2, 18]); // side air exhaust
        translate([4, sbs_W-12, zb-3]) cube([sbs_L-8, 4, 3]);                       // drain groove
        translate([bx+2, sbs_W-9, zb+2]) cube([12, 10, 8]);                         // NTC / TEC leads
    }
}
cold_housing();
