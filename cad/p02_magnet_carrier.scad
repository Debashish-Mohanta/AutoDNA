// P02  Magnet carrier — print PETG/ASA, 0.2 mm, 4 walls, 40 % gyroid
// 4 fingers carry N52 10x10x20 magnets (press-fit + CA glue) up into the
// heater-block slots. Driven by NEMA17 + integrated T8x2 lead screw.
include <params.scad>;
use <m01_heater_block.scad>;

car_L = 112; car_W = 26; car_T = 8;
finger = 9.8;         // finger section (slot is 10.6)
finger_len = 36;      // magnet occupies the top 20 mm
rod_dx = 48;          // guide-rod offset from centre (2 x 6 mm rods)
fy = 10 + mag_y - blk_W/2;   // finger Y offset = slot centre rel. to block centre (7.3)

module magnet_carrier() {
    difference() {
        union() {
            translate([-car_L/2, -car_W/2, 0]) rcube([car_L, car_W, car_T], 3);
            for (i=[0:n_samples-1])
                translate([tube_x(i)-blk_L/2 - finger/2, fy - finger/2, car_T])
                    cube([finger, finger, finger_len]);
            // nut boss
            cylinder(d=26, h=car_T);
        }
        // magnet pockets (top 20 mm of each finger)
        for (i=[0:n_samples-1])
            translate([tube_x(i)-blk_L/2 - (mag_w+0.15)/2, fy - (mag_w+0.15)/2, car_T+finger_len-mag_h])
                cube([mag_w+0.15, mag_w+0.15, mag_h+1]);
        // T8 lead-screw clearance + flanged brass nut (22 mm flange, 4x M3 on 16 PCD)
        translate([0,0,-1]) cylinder(d=10.5, h=car_T+2);
        for (a=[45:90:360]) rotate(a) translate([8,0,-1]) m3_hole(car_T+2);
        // guide-rod bushings: 6 mm rods, 6.3 mm printed bore (or LM6UU 12 mm OD)
        for (s=[-1,1]) translate([s*rod_dx, 0, -1]) cylinder(d=12.2, h=car_T+2);
    }
}
magnet_carrier();
