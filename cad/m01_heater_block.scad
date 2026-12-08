// M01  Heater / magnet block — MACHINED 6061-T6 aluminium (not printed)
// 4 x 2.0 mL tube bores, 4 vertical magnet slots, cartridge-heater bore,
// NTC thermistor bore, thermal-fuse pocket.
include <params.scad>;

function tube_x(i) = (blk_L - (n_samples-1)*tube_pitch)/2 + i*tube_pitch;   // 18,38,58,78

module heater_block() {
    difference() {
        cube([blk_L, blk_W, blk_H]);
        // tube bores (flat-bottom, then 2.0 mL tubes rest on their shoulder)
        for (i=[0:n_samples-1]) translate([tube_x(i), 10, blk_H-bore_depth]) {
            cylinder(d=tube2_bore, h=bore_depth+1);
            // conical bottom relief for round/conical tube tips
            translate([0,0,-4]) cylinder(d1=4, d2=tube2_bore, h=4.01);
        }
        // magnet slots: open through the bottom, stop 3 mm below top
        for (i=[0:n_samples-1])
            translate([tube_x(i)-mag_slot/2, 10+mag_y-mag_slot/2, -1])
                cube([mag_slot, mag_slot, blk_H-3+1]);
        // cartridge heater bore, along X, front-low
        translate([-1, 4.5, 7]) rotate([0,90,0]) cylinder(d=heater_d, h=62);
        // NTC thermistor bore between tubes 2 and 3, from the front face
        translate([blk_L/2, -1, 18]) rotate([-90,0,0]) cylinder(d=therm_d, h=9);
        // M3 tapped mounting holes on underside, at the ends (insulating standoffs)
        for (x=[5, blk_L-5], y=[8, 22]) translate([x, y, -1]) cylinder(d=2.5, h=8);
        // pocket for 85 degC thermal cut-off (series with heater) on back face end
        translate([blk_L-14, blk_W-3, 4]) cube([10, 4, 6]);
    }
}
heater_block();
