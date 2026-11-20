# This is Project Cupcake

--- 

- It's a `Mars Exploration Rover` Project that is put in a 5 x 5 grid.

- `1` is an obstacle, `0` is clear and `G` is final destination

- Four Inputs Provided: 

    1. `current_pos`
    2. `is_blocked`
    3. `current_direction`
    4. `goal_pos` (calculating distance from goal)

- Three Internal States:

    1. `memory_visited_cells`
    2. `consecutive_turns` (to avoid 360)
    3. `steps_taken` t_max = 25

- Three Actions:

    1. `MOVE`
    2. `WAIT`
    3. `TURN 90`

- Six Rules:

    1. `current_pos` == `goal_pos` = `PASS / WAIT`
    2. `sensor_clear` == `False` = `WAIT`
    3. `front_blocked` == `True` = `TURN`
    4. `front_blocked` == `False` AND `visited_cells[frontcell] > 0` AND `consecutive_turns < 3` AND `has_unblocked_neighbour(current_pos)` == `TURN`
    5. `front_blocked` == `False` AND (`visited_cells[front_cell]` == `0` OR `consecutive_turns >= 3`) AND `manhattan(front_cell, goal_pos)` <= `manhattan(curr_pos, goal_pos)` = MOVE
    6. `front_blocked` == `False` AND `consecutive_turns < 3` = `TURN` `ELSE` `MOVE` 