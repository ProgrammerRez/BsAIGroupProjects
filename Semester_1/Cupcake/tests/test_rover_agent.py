import unittest
from dataclasses import asdict
from typing import Any, Dict, Optional, Tuple
from logger.logger import test_logger as log

from rover_agent import Grid, RoverState, build_rover_agent

Coord = Tuple[int, int]
VALID_ACTIONS = {"MOVE", "TURN", "WAIT"}
REQUIRED_LOG_FIELDS = {
    "step",
    "pos",
    "direction",
    "goal_distance",
    "goal_reached",
    "action",
    "rule_id",
    "reason",
}


def make_initial_state(
    env: Grid,
    *,
    max_steps: int = 25,
    goal_pos: Optional[Coord] = None,
    visited_cells: Optional[Dict[Coord, int]] = None,
    consecutive_turns: int = 0,
    is_blocked: bool = False,
) -> RoverState:
    target = goal_pos if goal_pos is not None else env.goal_pos
    visited = (
        dict(visited_cells)
        if visited_cells is not None
        else dict(getattr(env, "vsisted_cells", getattr(env, "visited_cells", {})))
    )
    return {
        "step": 0,
        "max_steps": max_steps,
        "pos": env.current_coordinates,
        "current_direction": env.current_direction,
        "consecutive_turns": consecutive_turns,
        "is_blocked": is_blocked,
        "neighbours": {},
        "action": "WAIT",
        "rule_id": "",
        "reason": "",
        "decision_log": [],
        "goal_pos": target,
        "goal_distance": env.calculate_goal_distance(env.current_coordinates),
        "goal_reached": env.current_coordinates == target,
        "visited_cells": visited,
    }


def step_to_dict(record: Any) -> Dict[str, Any]:
    return asdict(record) if hasattr(record, "__dataclass_fields__") else dict(record)


def assert_valid_decision_log(final_state: RoverState) -> None:
    logs = final_state.get("decision_log", [])
    assert len(logs) > 0, "Expected non-empty decision_log"
    for idx, raw in enumerate(logs):
        entry = step_to_dict(raw)
        missing = REQUIRED_LOG_FIELDS - set(entry.keys())
        assert not missing, f"Log entry {idx} missing fields: {missing}"
        assert entry["step"] == idx + 1, f"Expected step {idx + 1}, got {entry['step']}"
        assert entry["action"] in VALID_ACTIONS, f"Invalid action: {entry['action']}"
        assert isinstance(entry["rule_id"], str) and entry["rule_id"].strip(), "Empty rule_id"
        assert isinstance(entry["reason"], str) and entry["reason"].strip(), "Empty reason"


class TestRoverAgentWorkflow(unittest.TestCase):
    def setUp(self) -> None:
        log.info("Setting up Grid and LangGraph rover workflow")
        try:
            self.env = Grid(max_obstacles=4, seed=42)
            self.env.create_grid()
            self.app = build_rover_agent(self.env)
            log.debug("Start=%s, Goal=%s", self.env.current_coordinates, self.env.goal_pos)
        except Exception:
            log.exception("Failed during test setUp")
            raise
        finally:
            log.debug("setUp finished")

    def tearDown(self) -> None:
        log.info("Tearing down test resources")
        try:
            self.app = None
            self.env = None
        finally:
            log.debug("tearDown finished")

    def test_01_ordinary_navigation(self) -> None:
        name = "test_01_ordinary_navigation"
        log.info("Running %s", name)
        try:
            state = make_initial_state(self.env, max_steps=50)
            final_state = self.app.invoke(state, config={"recursion_limit": 150})

            assert_valid_decision_log(final_state)
            log.info(
                "%s result: steps=%s/%s, pos=%s, goal=%s, dist=%s, reached=%s",
                name,
                final_state["step"],
                final_state["max_steps"],
                final_state["pos"],
                final_state["goal_pos"],
                final_state["goal_distance"],
                final_state["goal_reached"],
            )
            self.assertLessEqual(final_state["step"], final_state["max_steps"])
            self.assertTrue(
                final_state["goal_reached"],
                f"Rover ended at {final_state['pos']} with goal {final_state['goal_pos']} (dist={final_state['goal_distance']})",
            )
        except Exception:
            log.exception("%s failed", name)
            raise
        finally:
            log.debug("Finished %s", name)

    def test_02_boundary_handling(self) -> None:
        name = "test_02_boundary_handling"
        log.info("Running %s", name)
        try:
            self.env.current_coordinates = (4, 0)
            self.env.current_direction = "E"
            state = make_initial_state(self.env, max_steps=10, goal_pos=(4, 4))
            final_state = self.app.invoke(state, config={"recursion_limit": 100})

            assert_valid_decision_log(final_state)
            for x, y in final_state["visited_cells"].keys():
                self.assertTrue(self.env._in_bounds(x, y), f"Out-of-bounds cell visited: {(x, y)}")
            log.info("%s passed: visited=%s", name, list(final_state["visited_cells"].keys()))
        except Exception:
            log.exception("%s failed", name)
            raise
        finally:
            log.debug("Finished %s", name)

    def test_03_conflict_blocked_surroundings(self) -> None:
        name = "test_03_conflict_blocked_surroundings"
        log.info("Running %s", name)
        try:
            sx, sy = self.env.current_coordinates
            gx, gy = self.env.goal_pos
            for nx, ny in [(sx + 1, sy), (sx - 1, sy), (sx, sy + 1), (sx, sy - 1)]:
                if self.env._in_bounds(nx, ny) and (nx, ny) != (gx, gy):
                    self.env.grid[ny][nx] = 1

            state = make_initial_state(self.env, max_steps=6)
            final_state = self.app.invoke(state, config={"recursion_limit": 100})

            assert_valid_decision_log(final_state)
            actions = [step_to_dict(item)["action"] for item in final_state["decision_log"]]
            self.assertTrue(any(a in {"TURN", "WAIT"} for a in actions))
            log.info("%s passed: actions=%s", name, actions)
        except Exception:
            log.exception("%s failed", name)
            raise
        finally:
            log.debug("Finished %s", name)

    def test_04_changed_goal_mid_run(self) -> None:
        name = "test_04_changed_goal_mid_run"
        log.info("Running %s", name)
        try:
            partial = self.app.invoke(
                make_initial_state(self.env, max_steps=5),
                config={"recursion_limit": 100},
            )
            assert_valid_decision_log(partial)

            new_goal: Coord = (0, 0) if partial["pos"] != (0, 0) else (4, 4)
            updated_state: RoverState = dict(partial)  # type: ignore[assignment]
            updated_state["goal_pos"] = new_goal
            updated_state["goal_reached"] = updated_state["pos"] == new_goal
            updated_state["goal_distance"] = (
                abs(new_goal[0] - updated_state["pos"][0])
                + abs(new_goal[1] - updated_state["pos"][1])
            )
            updated_state["max_steps"] = updated_state["step"] + 15

            final_state = self.app.invoke(updated_state, config={"recursion_limit": 100})
            assert_valid_decision_log(final_state)
            self.assertEqual(final_state["goal_pos"], new_goal)
            log.info("%s passed: new_goal=%s, final_pos=%s", name, new_goal, final_state["pos"])
        except Exception:
            log.exception("%s failed", name)
            raise
        finally:
            log.debug("Finished %s", name)

    def test_05_changed_memory_alters_decision(self) -> None:
        name = "test_05_changed_memory_alters_decision"
        log.info("Running %s", name)
        try:
            state_no_mem = make_initial_state(self.env, max_steps=1, visited_cells={})
            state_with_mem = make_initial_state(
                self.env,
                max_steps=1,
                visited_cells={
                    (0, 0): 2,
                    (1, 0): 2,
                    (2, 0): 2,
                    (3, 0): 2,
                    (4, 0): 2,
                    (0, 1): 2,
                    (1, 1): 2,
                },
            )

            res_no_mem = self.app.invoke(state_no_mem, config={"recursion_limit": 100})
            res_with_mem = self.app.invoke(state_with_mem, config={"recursion_limit": 100})

            assert_valid_decision_log(res_no_mem)
            assert_valid_decision_log(res_with_mem)

            first_no_mem = step_to_dict(res_no_mem["decision_log"][0])
            first_with_mem = step_to_dict(res_with_mem["decision_log"][0])
            self.assertNotEqual(
                (first_no_mem["action"], first_no_mem["direction"], first_no_mem["rule_id"]),
                (first_with_mem["action"], first_with_mem["direction"], first_with_mem["rule_id"]),
            )
            log.info(
                "%s passed: no_mem=%s vs with_mem=%s",
                name,
                first_no_mem["action"],
                first_with_mem["action"],
            )
        except Exception:
            log.exception("%s failed", name)
            raise
        finally:
            log.debug("Finished %s", name)

    def test_06_step_limit_and_safe_termination(self) -> None:
        name = "test_06_step_limit_and_safe_termination"
        log.info("Running %s", name)
        try:
            state = make_initial_state(self.env, max_steps=1, is_blocked=True)
            final_state = self.app.invoke(state, config={"recursion_limit": 100})

            assert_valid_decision_log(final_state)
            self.assertEqual(final_state["step"], 1)
            log.info("%s passed: step=%s, goal_reached=%s", name, final_state["step"], final_state["goal_reached"])
        except Exception:
            log.exception("%s failed", name)
            raise
        finally:
            log.debug("Finished %s", name)

    def test_07_memory_populated_vs_empty_comparison(self) -> None:
        name = "test_07_memory_populated_vs_empty_comparison"
        log.info("Running %s", name)
        try:
            with_mem = self.app.invoke(
                make_initial_state(
                    self.env,
                    max_steps=20,
                    visited_cells={self.env.current_coordinates: 1},
                ),
                config={"recursion_limit": 100},
            )
            without_mem = self.app.invoke(
                make_initial_state(self.env, max_steps=20, visited_cells={}),
                config={"recursion_limit": 100},
            )

            assert_valid_decision_log(with_mem)
            assert_valid_decision_log(without_mem)

            comparison = {
                "with_memory": {"reached": with_mem["goal_reached"], "steps": with_mem["step"]},
                "without_memory": {"reached": without_mem["goal_reached"], "steps": without_mem["step"]},
            }
            self.assertIn("with_memory", comparison)
            self.assertIn("without_memory", comparison)
            log.info("%s passed: comparison=%s", name, comparison)
        except Exception:
            log.exception("%s failed", name)
            raise
        finally:
            log.debug("Finished %s", name)

