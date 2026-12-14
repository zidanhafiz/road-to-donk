import polars as pl
from awpy import Demo
d = Demo("demos/1-f528b59c-7380-499e-a6de-078a92a54ec2-1-1.dem")
cands = ["pitch","yaw","m_angEyeAngles","spotted","m_bSpotted","m_bSpottedByMask","spotted_by_mask","is_spotted",
         "is_alive","life_state","in_crouch","is_scoped","ducking","flash_duration","active_weapon_name",
         "m_entitySpottedState.m_bSpotted","m_entitySpottedState.m_bSpottedByMask","CCSPlayerPawn.m_entitySpottedState.m_bSpotted",
         "m_vecViewOffset","m_angEyeAngles[0]","eye_angles","view_angles","X","velocity"]
for c in cands:
    try:
        t = d.ticks([c])
        s = t[c]
        print(f"{c:55s} {str(s.dtype):10s} nonnull={s.len()-s.null_count():>8} sample={s.drop_nulls().head(3).to_list()}")
    except Exception as e:
        print(f"{c:55s} ERR {str(e)[:120]}")
