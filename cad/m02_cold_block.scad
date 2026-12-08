// M02  Cold block — MACHINED 6061 aluminium. 4 x 1.5 mL LoBind tube bores.
// Sits on a 40x40 TEC1-12706 (cold side up), hot side on heatsink + 40 mm fan.
include <params.scad>;
function cold_x(i) = (cold_L - (n_samples-1)*tube_pitch)/2 + i*tube_pitch;
module cold_block() {
    difference() {
        cube([cold_L, cold_W, cold_H]);
        for (i=[0:n_samples-1]) translate([cold_x(i), cold_W/2, cold_H-22]) {
            cylinder(d=tube15_bore, h=23);
            translate([0,0,-3]) cylinder(d1=3, d2=tube15_bore, h=3.01);
        }
        translate([cold_L/2, -1, 6]) rotate([-90,0,0]) cylinder(d=therm_d, h=12);   // NTC
        for (x=[4, cold_L-4]) translate([x, cold_W/2, -1]) cylinder(d=2.5, h=8);    // M3 tapped, clamp to sink
    }
}
cold_block();
