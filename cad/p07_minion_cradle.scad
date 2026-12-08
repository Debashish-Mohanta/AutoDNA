// P07  MinION Mk1D cradle — print PETG. Holds the device (ONT spec
// 55 W x 13 H x 125 D mm, 130 g) flat on the dry-zone shelf, lid free to open,
// USB-C exit at the rear, open underside for the device's own Peltier airflow.
include <params.scad>;
cl = 0.6; wall = 3; base = 3;
module minion_cradle() {
    L = mk1d_D + 2*cl + 2*wall;  W = mk1d_W + 2*cl + 2*wall;  H = base + 8;
    difference() {
        rcube([W, L, H], 4);
        translate([wall, wall, base]) cube([mk1d_W+2*cl, mk1d_D+2*cl, H]);
        translate([wall+8, wall+15, -1]) rcube([mk1d_W+2*cl-16, mk1d_D-30, base+2], 3);  // airflow window
        translate([W/2-8, L-wall-1, base]) cube([16, wall+2, H]);                          // USB-C exit // check side on your unit
        translate([-1, L/2-15, base+3]) cube([W+2, 30, H]);                                // finger cut-outs
    }
    // feet with M4 holes to deck
    for (y=[10, L-10]) for (x=[-8, W+8-12]) translate([x, y-6, 0]) difference(){ cube([12,12,base]); translate([6,6,-1]) cylinder(d=4.4,h=5);}
}
minion_cradle();
