import polars as pl
from awpy import Demo
pl.Config.set_tbl_cols(40); pl.Config.set_tbl_width_chars(250)
d = Demo("demos/1-f528b59c-7380-499e-a6de-078a92a54ec2-1-1.dem")
d.load("kills", "damages", "shots")
for n in ("kills", "damages", "shots"):
    df = getattr(d, n)
    print(n, df.height, df.columns)
print(d.shots.head(3))
for props in (["pitch","yaw"], ["m_angEyeAngles"], ["spotted"], ["m_bSpotted"], ["m_bSpottedByMask"], ["spotted_by_mask"], ["is_spotted"], ["velocity","velocity_x","velocity_y","velocity_z"], ["is_alive"], ["life_state"], ["in_crouch"], ["is_scoped"], ["ducking"], ["flash_duration"], ["active_weapon_name"]):
    try:
        t = d.ticks(props)
        print("OK ", props, t.columns, t.dtypes[-1], t.height)
    except Exception as e:
        print("ERR", props, str(e)[:150])
