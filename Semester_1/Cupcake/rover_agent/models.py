from dataclasses import dataclass
from typing import Tuple, Literal, Dict, Any, TypedDict, List

# This one is for Action Types
ActionType = Literal["MOVE", "TURN", "WAIT"]


# This object class will be handled as the state for the langgraph workflow
# This one is for decision logs
@dataclass
class StepRecord:
    step: int
    pos: tuple[int, int]
    direction: str
    goal_pos: tuple[int, int]
    goal_distance: int
    goal_reached: bool
    action: ActionType
    rule_id: str
    reason: str



class RoverState(TypedDict):
    
    # Current Variables
    step: int
    max_steps: int
    pos: Tuple[int, int]
    current_direction: Literal["N", "E", "W", "S"]

    # Episode Varaiables
    consecutive_turns: int

    # Block, Reason and Maneuver Variables
    is_blocked: bool
    neighbours: Dict[str, [str, Any]]
    action: Literal["MOVE", "TURN", "WAIT"]
    rule_id: str
    reason: str
    decision_log: List[StepRecord]

    # Goal Attributes
    goal_pos: Tuple[int, int]
    goal_distance: int
    goal_reached: bool

    # Memory
    visited_cells: Dict[Tuple[int, int], int]

