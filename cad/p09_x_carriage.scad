// P09  X-carriage plate — bolts to MGN12H carriage (20x20 M3), clamps both GT2
// belt ends, carries the vertical MGN9 Z rail + NEMA17 T8 Z drive.
// Print PETG-CF or ASA, 0.2 mm, 6 walls, 60 %.
include <params.scad>;
W = 70; H = 90; T = 8;
module x_carriage() {
    difference() {
        union() {
            rcube([W, H, T], 4);
            for (x=[4, W-16]) translate([x, -12, 0]) cube([12, 12, 18]);   // belt clamp towers
        }
        for (x=[-10,10], y=[-10,10]) translate([W/2+x, 22+y, -1]) m3_hole(T+2);   // MGN12H
        for (y=[45, 60, 75]) for (x=[W/2-7.5, W/2+7.5]) translate([x, y, -1]) m3_insert(T+2); // MGN9 rail
        for (x=[4, W-16]) for (z=[5, 12]) translate([x-1, -6.5, z]) cube([14, 1.6, 2]); // GT2 tooth slots
        translate([W/2, H-10, -1]) cylinder(d=6, h=T+2);    // cable tie anchor
    }
}
x_carriage();
