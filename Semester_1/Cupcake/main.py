from rover_agent import Grid, RoverState, build_rover_agent

def main():
    env = Grid(max_obstacles=4, seed=42)
    env.create_grid()
    app = build_rover_agent(env)

    initial_state: RoverState = {
        "step": 0,
        "max_steps": 25,
        "pos": env.current_coordinates,
        "current_direction": env.current_direction,
        "goal_pos": env.goal_pos,
        "goal_distance": env.calculate_goal_distance(env.current_coordinates),
        "goal_reached": False,
        "is_blocked": False,
        "consecutive_turns": 0,
        "visited_cells": dict(env.vsisted_cells),
        "action": "WAIT",
        "rule_id": "",
        "reason": "",
        "decision_log": [],
    }

    final_state = app.invoke(initial_state, config={"recursion_limit": 100})
    for row in final_state["decision_log"]:
        print(row)

if __name__ == "__main__":
    main()