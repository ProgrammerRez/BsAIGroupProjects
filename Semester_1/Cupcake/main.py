from rover_agent import Grid, RoverState, build_rover_agent
from logger.logger import main_logger as log
from dotenv import load_dotenv
import pandas as pd
import os

# Loading the ENV Variables
load_dotenv(".env")

# Loading the Output Dir for the Logs DataFrame
OUTPUT_DIR = os.getenv("OUTPUT_DIR", "./decision_logs.csv") 


def main():

    log.info("Preparing Agent State.....")

    # Preparing the Environment
    env = Grid(max_obstacles=4, seed=42)
    env.create_grid()
    app = build_rover_agent(env)

    # Preparing the Initial Statne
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

    # Prepping a DataFrame for Recording the Logs in a MORE Permanent State
    dir, _ =  os.path.split(OUTPUT_DIR)
    if not os.path.exists(dir):
        os.makedirs(dir, exist_ok=True)
    
    # Running the Agent
    log.info("Starting the Agent Loop")
    final_state = app.invoke(initial_state, config={"recursion_limit": 100})
    for row in final_state["decision_log"]:
        print(row)
    
    df = pd.DataFrame(data=final_state["decision_log"])
    df.to_csv(OUTPUT_DIR)

if __name__ == "__main__":
    main()