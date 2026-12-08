// =====================================================================
//  AutoDNA-Nano  —  shared parameters (all dimensions in mm)
//  Rev A, 2026-11.  Measure your own labware/tips before printing:
//  every value marked  // MEASURE  depends on brand/lot.
// =====================================================================

$fn = 64;

// ---------- Frame (2020 aluminium extrusion) -------------------------
ext          = 20;          // extrusion section
frame_W      = 560;         // X, outer
frame_D      = 360;         // Y, outer
frame_H      = 520;         // Z, outer
deck_z       = 80;          // top of deck plate above frame base
deck_t       = 5;           // 5 mm 6061 plate (laser/waterjet)
deck_W       = frame_W - 2*ext;   // 520
deck_D       = frame_D - 2*ext;   // 320

// ---------- SBS / ANSI-SLAS footprint --------------------------------
sbs_L        = 127.76;
sbs_W        = 85.48;
slot_pitch_x = 136;
slot_pitch_y = 96;
slot_x0      = 20;          // deck-local origin of slot A1 (front-left)
slot_y0      = 50;

// ---------- Tubes ----------------------------------------------------
tube2_od     = 10.9;        // 2.0 mL Safe-Lock body OD        // MEASURE
tube2_bore   = 11.1;        // bore with 0.1 mm radial clearance
tube15_od    = 10.8;        // 1.5 mL LoBind body OD           // MEASURE
tube15_bore  = 11.0;
tube_pitch   = 20;          // 4 tubes in a row, 20 mm pitch
n_samples    = 4;

// ---------- Heater / magnet block (machined 6061-T6) ------------------
blk_L        = 96;          // X
blk_W        = 30;          // Y
blk_H        = 36;          // Z
bore_depth   = 30;
mag_w        = 10;          // N52 block magnet 10 x 10 x 20
mag_h        = 20;
mag_slot     = 10.6;        // slot for magnet (0.3 mm clearance)
mag_y        = 12.3;        // slot centre offset from tube axis
heater_d     = 6.2;         // 24 V 40 W cartridge heater 6 x 20
therm_d      = 3.2;         // glass-bead NTC 100k in thermal paste

// ---------- Cold block -----------------------------------------------
cold_L       = 96;
cold_W       = 40;          // matches 40 x 40 TEC1-12706
cold_H       = 26;
tec          = 40;
tec_t        = 3.9;

// ---------- Pipette head ---------------------------------------------
syr_barrel_d = 10.3;        // Hamilton 1 mL gastight barrel   // MEASURE
syr_flange_t = 3.2;         // finger-flange thickness         // MEASURE
syr_flange_w = 20.5;        //                                 // MEASURE
syr_stroke   = 60;          // 1 mL over 60 mm  -> 16.7 uL/mm
nema17       = 42.3;
nema17_bolt  = 31;          // M3 bolt square
mgn9_hole    = 15;          // MGN9H carriage hole pattern 15 x 10 (check)
mgn12_hole   = 20;          // MGN12H carriage hole pattern 20 x 20

// ---------- Tip (1000 uL universal) -----------------------------------
tip_collar_od = 9.6;        // OD of tip top collar            // MEASURE
cone_top_d    = 7.4;        // cone OD at shoulder             // MEASURE
cone_tip_d    = 5.6;        // cone OD at bottom               // MEASURE
cone_len      = 12;
strip_slot_w  = 8.2;        // stripper slot: > cone, < collar

// ---------- MinION Mk1D (ONT spec: 55 W x 13 H x 125 D mm, 130 g) ------
mk1d_W = 55; mk1d_H = 13; mk1d_D = 125;

// ---------- helpers ---------------------------------------------------
module rcube(size, r=3) {          // rounded-vertical-edge cube
    hull() for (x=[r, size[0]-r], y=[r, size[1]-r])
        translate([x, y, 0]) cylinder(r=r, h=size[2]);
}
module m3_hole(h=50)   { cylinder(d=3.4, h=h); }
module m3_insert(h=6)  { cylinder(d=4.2, h=h); }   // heat-set insert M3x5.7
module nema17_face(h=10) {
    cylinder(d=22.5, h=h);
    for (x=[-1,1], y=[-1,1]) translate([x*nema17_bolt/2, y*nema17_bolt/2, 0]) m3_hole(h);
}
