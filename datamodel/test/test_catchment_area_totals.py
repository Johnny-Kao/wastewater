import os
import unittest

import psycopg

from .utils import DEFAULT_PG_SERVICE, DbTestBase


class TestCatchmentAreaTotals(unittest.TestCase, DbTestBase):
    @classmethod
    def setUpClass(cls):
        pgservice = os.environ.get("PGSERVICE") or DEFAULT_PG_SERVICE
        cls.conn = psycopg.connect(f"service={pgservice}")

    @classmethod
    def tearDownClass(cls):
        cls.conn.rollback()
        cls.conn.close()

    def make_log_card(self, identifier, x, **fields):
        structure = self.insert(
            "vw_tww_wastewater_structure",
            {
                "identifier": identifier,
                "ws_type": "special_structure",
                "situation3d_geometry": self.make_point_2d(x, 1200000),
            },
        )
        node = self.select("vw_tww_wastewater_structure", structure)["wn_obj_id"]
        card = self.insert(
            "log_card", {"fk_pwwf_wastewater_node": node, **fields}, schema="tww_od"
        )
        return card, node

    def make_totals(self, node):
        hydraulic_data = self.insert(
            "hydraulic_char_data",
            {"fk_wastewater_node": node, "status": 6372},
            schema="tww_od",
        )
        return self.insert(
            "catchment_area_totals",
            {"fk_hydraulic_char_data": hydraulic_data},
            schema="tww_od",
        )

    def assert_totals(self, obj_id, expected):
        self.cursor().execute(
            "REFRESH MATERIALIZED VIEW tww_app.vw_catchment_area_totals_aggregated"
        )
        row = self.select("vw_catchment_area_totals_aggregated", obj_id)
        self.assertIsNotNone(row)
        for field, value in expected.items():
            self.assertEqual(row[field], value, field)

    def test_direct_catchment_without_main_structure(self):
        card, node = self.make_log_card("Standalone card", 2600000)
        totals = self.make_totals(node)
        self.insert(
            "catchment_area",
            {
                "surface_area": 10,
                "fk_special_building_ww_current": card,
                "population_density_current": 20,
                "seal_factor_ww_current": 30,
                "discharge_coefficient_ww_current": 40,
                "waste_water_production_current": 3,
            },
            schema="tww_od",
        )
        self.assert_totals(
            totals,
            {
                "surface_area": 10,
                "surface_imp": 3,
                "surface_red": 4,
                "population": 200,
                "waste_water_production": 3,
            },
        )

    def test_direct_areas_are_not_multiplied_by_upstream_cards(self):
        card, node = self.make_log_card("Main card", 2600100)
        subordinate, _ = self.make_log_card("Subordinate card", 2600200, fk_main_structure=card)
        upstream, _ = self.make_log_card("Upstream card", 2600300)
        tributary, _ = self.make_log_card("Tributary card", 2600400)
        totals = self.make_totals(node)

        self.insert(
            "catchment_area",
            {
                "surface_area": 10,
                "fk_special_building_rw_current": subordinate,
                "fk_special_building_rw_planned": subordinate,
                "seal_factor_rw_current": 20,
                "seal_factor_rw_planned": 70,
                "discharge_coefficient_rw_current": 30,
                "discharge_coefficient_rw_planned": 80,
            },
            schema="tww_od",
        )
        self.insert(
            "catchment_area",
            {
                "surface_area": 4,
                "fk_special_building_ww_current": upstream,
                "population_density_current": 20,
                "waste_water_production_current": 3,
            },
            schema="tww_od",
        )
        expected = {
            "surface_area": 10,
            "surface_imp": 2,
            "surface_red": 3,
            "surface_dim": 10,
            "surface_imp_dim": 7,
            "surface_red_dim": 8,
            "population": 0,
            "waste_water_production": 0,
        }
        self.assert_totals(totals, expected)

        self.update("log_card", {"fk_next_special_building": card}, upstream, schema="tww_od")
        expected.update(population=80, waste_water_production=3)
        self.assert_totals(totals, expected)

        # Two upstream cards in series and then in parallel.
        self.update("log_card", {"fk_next_special_building": upstream}, tributary, schema="tww_od")
        self.assert_totals(totals, expected)
        self.update("log_card", {"fk_next_special_building": card}, tributary, schema="tww_od")
        self.assert_totals(totals, expected)

    def test_circular_downstream_references(self):
        view = "tww_app.vw_catchment_area_totals_aggregated"
        for multi_node in (False, True):
            with self.subTest(multi_node=multi_node), self.conn.transaction(force_rollback=True):
                a, node_a = self.make_log_card("Terminal", 2601000)
                b, node_b = self.make_log_card("Upstream", 2601100)
                c, node_c = self.make_log_card("Independent", 2601200)
                d, node_d = self.make_log_card("Tributary", 2601300)
                totals = {
                    card: self.make_totals(node)
                    for card, node in ((a, node_a), (b, node_b), (c, node_c), (d, node_d))
                }
                for card, population in ((a, 10), (b, 20), (c, 30), (d, 40)):
                    self.insert(
                        "catchment_area",
                        {
                            "surface_area": 1,
                            "fk_special_building_ww_current": card,
                            "population_density_current": population,
                            "waste_water_production_current": population,
                        },
                        schema="tww_od",
                    )
                self.update("log_card", {"fk_next_special_building": a}, b, schema="tww_od")
                self.update("log_card", {"fk_next_special_building": b}, d, schema="tww_od")
                self.assert_totals(totals[a], {"population": 70, "waste_water_production": 70})
                self.assert_totals(totals[c], {"population": 30})

                downstream = b if multi_node else a
                self.update(
                    "log_card", {"fk_next_special_building": downstream}, a, schema="tww_od"
                )
                for query in (
                    f"REFRESH MATERIALIZED VIEW {view}",
                    f"REFRESH MATERIALIZED VIEW CONCURRENTLY {view}",
                    "SELECT tww_app.refresh_materialized_views('tww_app', NULL, true)",
                ):
                    self.cursor().execute(query)
                    for affected in (a, b, d):
                        row = self.select("vw_catchment_area_totals_aggregated", totals[affected])
                        self.assertFalse(row["topology_valid"])
                        for field, value in row.items():
                            if field not in ("obj_id", "topology_valid"):
                                self.assertIsNone(value, field)
                    row = self.select("vw_catchment_area_totals_aggregated", totals[c])
                    self.assertTrue(row["topology_valid"])
                    self.assertEqual(row["population"], 30)
                    self.assertEqual(
                        self.select("log_card", a, schema="tww_od")["fk_next_special_building"],
                        downstream,
                    )

                before = self.cursor()
                before.execute(
                    "SELECT to_jsonb(cat) FROM tww_od.catchment_area_totals cat ORDER BY obj_id"
                )
                original = before.fetchall()
                with self.assertRaisesRegex(
                    psycopg.Error,
                    "Cannot update stored catchment totals: invalid log card topology",
                ), self.conn.transaction():
                    self.cursor().execute(
                        "SELECT tww_app.update_catchment_area_totals(NULL, true)"
                    )
                after = self.cursor()
                after.execute(
                    "SELECT to_jsonb(cat) FROM tww_od.catchment_area_totals cat ORDER BY obj_id"
                )
                self.assertEqual(after.fetchall(), original)

                self.update("log_card", {"fk_next_special_building": None}, a, schema="tww_od")
                self.assert_totals(
                    totals[a],
                    {"population": 70, "waste_water_production": 70, "topology_valid": True},
                )
                self.assert_totals(totals[c], {"population": 30, "topology_valid": True})


if __name__ == "__main__":
    unittest.main()
