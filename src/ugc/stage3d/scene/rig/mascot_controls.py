"""Every control of the mascot and its resting value."""
NEUTRAL = dict(
    # head and body
    head_turn=0., head_nod=0., head_tilt=0., head_x=0., head_y=0., head_z=0., head_squash=0.,
    body_lean=0., body_side=0., body_turn=0., body_z=0., body_squash=0., root_x=0., root_y=0., root_z=0.,
    # eyes: lid angles in degrees above/below the eye's centre
    look_x=0., look_z=0., lid_up=50., lid_low=-56., lid_tilt=0., lid_arch=34., low_arch=-32., blink=0., wink_l=0., wink_r=0.,
    eye_size=1., iris=.62, pupil=.27, spark=1., cross=0.,
    # brows
    brow_h=0., brow_ang=0., brow_curve=.5, brow_in=0., brow_skew=0.,
    # mouth
    mouth_w=.15, mouth_open=0., mouth_smile=.45, mouth_top=.3, mouth_skew=0., mouth_x=0., mouth_z=0., mouth_round=0., mouth_wave=0.,
    teeth_up=0., teeth_low=0., tooth_lines=0., tongue=.6, tongue_out=0., jaw=0.,
    cheek=0., puff=0., blush=.25, pale=0.,
    # antennae, wings, coat, glow
    ant_up=.75, ant_out=.55, ant_curl=.35, ant_skew=0., coat=0.08, wings=0., wing_beat=0., scarf=0.,
    glow=1., glow_r=1., glow_g=.50, glow_b=.05,
    # drops
    tear=0., tear_slide=.3, sweat=0.,
    # hands: position in body space (mirrored in x for the right hand), finger direction, palm normal, curls
    lh_x=.50, lh_y=-.10, lh_z=.50, lh_fx=.10, lh_fy=-.18, lh_fz=-1., lh_px=-1., lh_py=.1, lh_pz=0.,
    lh_thumb=.25, lh_index=.28, lh_mid=.36, lh_pinky=.42, lh_spread=.35, lh_head=0., lh_elbow=0.,
    rh_x=.50, rh_y=-.10, rh_z=.50, rh_fx=.10, rh_fy=-.18, rh_fz=-1., rh_px=-1., rh_py=.1, rh_pz=0.,
    rh_thumb=.25, rh_index=.28, rh_mid=.36, rh_pinky=.42, rh_spread=.35, rh_head=0., rh_elbow=0.,
    # feet
    lf_x=0., lf_y=0., lf_z=0., rf_x=0., rf_y=0., rf_z=0., feet_turn=16.,
)
