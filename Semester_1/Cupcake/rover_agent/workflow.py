from typing import Literal
from .models import RoverState
from logger.logger import agent_logger as log
from langgraph.graph import StateGraph, END, START
from .grid import Grid


# Creating the Node Steps - Percieve - Update Surroundings - Reason - Act

def build_rover_agent(env: Grid):
    """This function will build the whole workdlow"""

    def percieve_node(state: RoverState) -> dict:
        """This node percieves the surroundings and updates the state accordingly"""
        try:
            log.info("Percieving Environment and Surroundings")
            
            # Percieving the Situation First
            env.current_coordinates = state["pos"]
            env.current_direction = state["current_direction"]
            env.consecutive_turns = state["consecutive_turns"]
            env.vsisted_cells = dict(state["visited_cells"])
            env.goal_pos = state["goal_pos"]

            # Checking for Blocking and calculating distance from goal
            is_blocked = env.check_forward_blocked()
            env.is_blocked = is_blocked
            env.unblocked_neighbours = env.check_surroundings()
            dist = env.calculate_goal_distance(state["pos"])

            return {
                "is_blocked": is_blocked,
                "goal_distance": dist,
                "goal_reached": state["pos"] == state["goal_pos"]
            }
        except Exception as e:
            log.error(f"Perception Error: {e}")
            raise ValueError(f"Perception Error: {e}")

    def reason_node(state: RoverState) -> dict:
        """This node will be the reasoning step of the workflow"""
        try:
            log.info("Reasoning Probable Response")
            action, reason_id, reason = env.rule_based_routing()
            return{
                "action": action,
                "rule_id": reason_id,
                "reason": reason
            }
        except Exception as e:
            log.error(f"Reasoning Error: {e}")
            raise ValueError(f"Reasoning Error: {e}")
    
    def act_and_log_node(state: RoverState) -> dict:
        # """This node will be the act and log center of the workflow"""
        try:
            log.info("Acting and Logging Actions")
        
            # First loading the variables for change if there
            next_step = state["step"] + 1
            pos = state["pos"]
            direction = state["current_direction"]
            turns = state["consecutive_turns"]
            visited = dict(state["visited_cells"])
            action = state["action"]

            # Then based on action changing values
            if action == "MOVE" and not state["is_blocked"]:
                nx, ny = env.get_forward_cell()
                if env._in_bounds(nx, ny) and env.grid[ny][nx] != 1:
                    env.grid[pos[1]][pos[0]] = 0
                    env.grid[ny][nx] = -1
                    pos = (nx, ny)
                    visited[(nx, ny)] = visited.get((nx, ny), 0) + 1
                    env.consecutive_turns = 0
                            
            elif action == "TURN":
                direction = env._pick_turn_direction()
                turns += 1
        
            # Updating Values inside Grid
            env.current_coordinates = pos
            env.current_direction = direction
            env.consecutive_turns = turns
            env.vsisted_cells = visited

            goal_distance = env.calculate_goal_distance(pos)
            reached = state["goal_reached"] or (pos==state["goal_pos"])
        
            # Creating Decision Log Entry
            entry = {
                "step": next_step,
                "pos": pos,
                "direction": direction,
                "goal_distance": goal_distance,
                "goal_reached": reached,
                "action": action,
                "rule_id": state["rule_id"],
                "reason": state["reason"],
            }

            return {
                "step": next_step,
                "pos": pos,
                "current_direction": direction,
                "consecutive_turns": turns,
                "visited_cells": visited,
                "goal_distance": goal_distance,
                "goal_reached": reached,
                "decision_log": [*state["decision_log"], entry]
            }
        except Exception as e:
            log.error(f"Action and Logging Error: {e}")
            raise ValueError(f"Action and Logging Error: {e}")

    def should_continue(state: RoverState) -> Literal["continue", "end"]:
        """This node will decide whether the loop continues or not"""
        if state["goal_reached"] or state["step"] >= state["max_steps"]:
            return "end"
        return "continue"

    
    # Finally Making the Workflow

    workflow = StateGraph(RoverState)

    # Adding Nodes
    workflow.add_node("percieve", percieve_node)
    workflow.add_node("reason", reason_node)
    workflow.add_node("act_and_log", act_and_log_node)

    # Adding Edges
    workflow.add_edge(START, "percieve")
    workflow.add_edge("percieve", "reason")
    workflow.add_edge("reason", "act_and_log")
    workflow.add_conditional_edges(
        "act_and_log",
        should_continue,
        {
            "continue": "percieve",
            "end": END
        }
        )
    
    return workflow.compile()