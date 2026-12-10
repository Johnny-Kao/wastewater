-- Every downstream chain in the GEP aggregation must end at NULL.
CREATE OR REPLACE FUNCTION tww_app.log_card_unrooted_ids()
RETURNS TABLE(obj_id text)
LANGUAGE sql STABLE AS $$
    WITH RECURSIVE rooted(obj_id) AS (
        SELECT lc.obj_id FROM tww_od.log_card lc
        WHERE lc.fk_next_special_building IS NULL
        UNION ALL
        SELECT lc.obj_id FROM tww_od.log_card lc
        JOIN rooted r ON lc.fk_next_special_building = r.obj_id
    )
    SELECT lc.obj_id::text FROM tww_od.log_card lc
    WHERE NOT EXISTS (SELECT 1 FROM rooted r WHERE r.obj_id = lc.obj_id)
    ORDER BY lc.obj_id;
$$;

CREATE OR REPLACE FUNCTION tww_app.assert_log_card_topology(invalid_ids text)
RETURNS boolean LANGUAGE plpgsql STABLE AS $$
BEGIN
    IF invalid_ids IS NOT NULL THEN
        RAISE EXCEPTION 'Log card downstream chains do not terminate: %', invalid_ids
            USING ERRCODE = '23514', CONSTRAINT = 'log_card_downstream_terminates';
    END IF;
    RETURN true;
END;
$$;
