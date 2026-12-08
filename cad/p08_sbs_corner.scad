// P08  SBS slot locating corner (print 4 per slot = 24, PETG). Screw to deck
// with M3; the 2 front corners carry a 1 mm leaf spring to bias labware back-left.
include <params.scad>;
module sbs_corner(spring=false) {
    difference() {
        union() { cube([16, 4, 8]); cube([4, 16, 8]); translate([0,0,0]) cube([16,16,2]); }
        translate([10, 10, -1]) m3_hole(4);
        translate([10, 10, 1.2]) cylinder(d=6.2, h=2);
    }
    if (spring) translate([4, 4, 2]) difference(){ cube([10, 1.2, 5]); }
}
sbs_corner(); translate([22,0,0]) sbs_corner(true);
