from awpy import Demo
d = Demo("demos/1-f528b59c-7380-499e-a6de-078a92a54ec2-1-1.dem")
cands = ["m_entitySpottedState.m_bSpottedByMask.0000","m_entitySpottedState.m_bSpottedByMask.0001",
         "m_entitySpottedState.m_bSpottedByMask[0]","m_entitySpottedState.m_bSpottedByMask.0",
         "m_bSpottedByMask.0000","m_entitySpottedState.m_bSpottedByMask.00",
         "m_vecViewOffset.m_vecZ","m_vecViewOffset.z","m_vecViewOffset", "CBodyComponentBaseAnimGraph.m_vecViewOffset",
         "m_flDuckAmount","m_pMovementServices.m_flDuckAmount","m_bDucked","m_pMovementServices.m_bDucked",
         "m_bIsScoped","m_lifeState","m_iHealth","health","m_flFlashDuration","m_hActiveWeapon",
         "m_pWeaponServices.m_hActiveWeapon","m_iPlayerSlot", "m_nPlayerSlot", "entity_id", "m_pEntity"]
for c in cands:
    try:
        s = d.ticks([c])[c]
        print(f"{c:52s} {str(s.dtype):9s} nonnull={s.len()-s.null_count():>8} sample={s.drop_nulls().unique().head(5).to_list()}")
    except Exception as e:
        print(f"{c:52s} ERR {str(e)[:120]}")
