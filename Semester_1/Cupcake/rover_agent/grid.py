from .models import StepRecord, ActionType
from random import randint
import numpy as np
from dotenv import load_dotenv
import os

load_dotenv(".env")

# This variable will decide the max obstacles created in the grid

MAX_OBSTACLES = int(os.getenv("MAX_OBSTACLES", 5)) 


# This class is the main environment object for the whole project
class Grid:
    def __init__(self, max_obstacles: int | None = MAX_OBSTACLES, seed: int | None = None) -> None:
        """Initializing Class Attributes"""
        
        if seed is not None:
            np.random.seed(seed)
        
        self.max_obstacles = max_obstacles
        self.grid = None
        
        
        self.current_coordinates = (0, 0)
        self.current_direction = "S"
        self.consecutive_turns = 0
        self.steps_taken = 0
        
        self.is_blocked = False
        self.unblocked_neighbours = {}

        self.goal_pos = None
        self.goal_distance = None
        self.goal_reached = False
        self.goal_history = []

        self.vsisted_cells: dict = {(0,0): 1}
        self.decision_log: [StepRecord] = []

        self.directions = {
            "N": (0, -1),
            "E": (1, 0),
            "W": (-1, 0),
            "S": (0, 1)
        }

        self.turn_order = ["N", "E", "W", "S"]

    # This function generates a random coordinate
    def _generate_random_coordiante(self):
        return (randint(0,4), randint(0, 4))

    def create_grid(self):
        """This function is responsible for creating the whole 5x5 grid"""
        grid = np.zeros((5,5))
        start = (0, 0)

        # First create the goal
        goal = self._generate_random_coordiante()
        while goal == start:
            goal = self._generate_random_coordiante()
        
        self.goal_pos = goal
        grid[goal[1]][goal[0]] = 2

        # Creating Obstacles without overwriting start or goal
        
        placed = 0
        attempts = 0

        while placed < self.max_obstacles and attempts < 100:
            x, y = self._generate_random_coordiante()
            if (x, y) != start and (x, y) != goal and grid[y][x] == 0:
                grid[y][x] = 1
                placed += 1
            attempts += 1

        grid[start[1]][start[0]] = -1
        self.grid = grid

        self.current_coordinates = start
        self.goal_reached = False
        self.goal_history = []
        self.update_goal_tracking()
        self.unblocked_neighbours = self.check_surroundings()

    def calculate_goal_distance(self, current_pos: tuple):
        """This function calculates the manhattan distance from current position to 
        goal position"""
        current_x, current_y = current_pos
        goal_x, goal_y = self.goal_pos

        goal_distance = abs(current_x - goal_x) + abs(current_y - goal_y)
        return goal_distance
    
    def update_goal_tracking(self):
        """This function updates the goal tracking variables"""
        dist = self.calculate_goal_distance(self.current_coordinates)
        reached = self.current_coordinates == self.goal_pos
        self.goal_distance = dist

        if reached:
            self.goal_reached = True
        
        self.goal_history.append({
            "step": self.steps_taken,
            "pos": self.current_coordinates,
            "goal": self.goal_pos,
            "distance": dist,
            "reached": self.goal_reached
        })

    def _in_bounds(self, x: int, y: int):
        """This function checks if machine is in bounds"""
        rows, cols = self.grid.shape
        return 0 <= x < cols and 0 <= y < rows  
    
    def get_forward_cell(self):
        """This function gets the forward cell with respect to the position of the rover"""
        x, y = self.current_coordinates
        dx, dy = self.directions[self.current_direction]
        return (x+dx, y+dy)
    
    def check_forward_blocked(self):
        """This function checks if the forward cell is blocked"""
        x, y = self.get_forward_cell()
        if not self._in_bounds(x, y):
            return True
        return bool(self.grid[y][x]==1)

    def check_surroundings(self):
        """This function provides viable routes when blocked"""
        x, y = self.current_coordinates
        row, cols = self.grid.shape
        neighbours = {}
        
        # Iterating in every direction
        for name, (dx, dy) in self.directions.items():
            nx, ny = x + dx, y + dy

            # Within bounds condition
            if 0 <= nx < cols and 0 <= ny < row and self.grid[ny][nx] != 1:
                neighbours[name] = {
                    "coordinates": (nx, ny),
                    "visits": self.vsisted_cells.get((nx, ny), 0),
                    "goal_distance": self.calculate_goal_distance((nx, ny)),
                    "value": self.grid[ny][nx]
                }
        return neighbours

    def _pick_turn_direction(self):
        """This function picks the turn direction based on minimum visits and distance from goal"""
        if self.unblocked_neighbours:
            best_dir = min(
                self.unblocked_neighbours.keys(),
                key = lambda d:(
                    self.unblocked_neighbours[d]["visits"],
                    self.unblocked_neighbours[d]["goal_distance"]
                )
            )
            return best_dir
        
        idx = self.turn_order.index(self.current_direction)
        return self.turn_order[(idx+1) % len(self.turn_order)]

    def rule_based_routing(self) -> [ActionType, str, str]:
        """This function applies all the rules for the navigation"""

        # First Creating the Required Variables
        forward_cell = self.get_forward_cell()
        curr_dist = self.calculate_goal_distance(self.current_coordinates)
        fwd_distance = self.calculate_goal_distance(forward_cell)
        fwd_visits = self.vsisted_cells.get(forward_cell, 0)

        forward_cell = (
            self.current_coordinates[0] + self.directions[self.current_direction][0], 
            self.current_coordinates[1] + self.directions[self.current_direction][1]
            )

        # First Success Condition
        if self.current_coordinates == self.goal_pos:
            return "WAIT", "R1", f"Rover reached goal_pos at {self.goal_pos}"
        
        # Second and Third Block Condition
        if self.is_blocked:
            return "TURN", "R2", f"Path Ahead for Forward Cell {forward_cell} is blocked, turining to open route"

        has_unvisited_neighbour = any(
            info["visits"] for info in self.unblocked_neighbours.values()
        )

        # Fourth Condition Not Getting Stuck
        if fwd_visits > 1 and has_unvisited_neighbour and self.consecutive_turns < 3:
            return "TURN", "R3", f"Forward Cell Already Visited {fwd_visits} times. Found unvisited neighbour; Turning..."
        
        # Find and Verify Shorter Route
        if (fwd_visits == 0 or self.consecutive_turns >= 3) and fwd_distance <= curr_dist: 
            return "MOVE", "R4", f"Forward Cell is Closer to Goal. Moving There.."

        # Last Condition where if it's clear then move
        if self.consecutive_turns < 3:
            return "MOVE", "R5", f"Clear Path Ahead Moving to Forward Cell {forward_cell}"
        
        
        return ("TURN", "R6", "Fallback turn after consecutive moves/turns.")

    def step(self) -> StepRecord:
        """This function is responsible for updating throughout the loop"""
        # 1. Percieve & 2. Update Surroundings
        self.is_blocked = self.check_forward_blocked()
        self.unblocked_neighbours = self.check_surroundings()

        # 3. Reason & 4. Act
        action, rule_id, reason = self.rule_based_routing()
        prev_x, prev_y = self.current_coordinates
        

        # Act based on Action
        if action == "MOVE":
            nx, ny = self.get_forward_cell()
            if self._in_bounds(nx, ny) and self.grid[ny][nx] != 1:
                self.grid[prev_y][prev_x] = 0
                self.grid[ny][nx] = -1
                self.current_coordinates = (nx, ny)
                self.vsisted_cells[(nx, ny)] = self.vsisted_cells.get((nx, ny), 0) + 1
                self.consecutive_turns = 0
        
        if action == "TURN":
            self.current_direction = self._pick_turn_direction()
            self.consecutive_turns += 1
        
        
        # Update Goal Tracking
        self.update_goal_tracking()

        # Then recording the decisions
        record = StepRecord(
            step = self.steps_taken,
            pos = self.current_coordinates,
            direction = self.current_direction,
            goal_pos = self.goal_pos,
            goal_distance = self.goal_distance,
            goal_reached = self.goal_reached,
            action = action,
            rule_id = rule_id,
            reason = reason
        )

        return record
