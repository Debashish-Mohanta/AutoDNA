"""Gazebo (Harmonic) digital twin for AutoDNA-Nano.

geometry  : frames + model names shared with sim/build_world.py
scene     : gz-transport client (poses, markers, status topic)
twin      : liquid / bead / DNA mass-balance model of the deck
transport : GazeboTransport — drop-in for MoonrakerTransport/SimTransport
sequencing: post-extraction hand-off, library prep and MinION run (simulated)
"""
