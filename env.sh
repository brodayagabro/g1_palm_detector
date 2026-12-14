#!/usr/bin/env bash
# Source in each terminal, including before the first colcon build.
palm_repo_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P) || return 1
source /opt/ros/humble/setup.bash || return 1
if [[ -f $HOME/ros2_humble/ros2-linux/setup.bash ]]; then
    source "$HOME/ros2_humble/ros2-linux/setup.bash" || return 1
fi
if [[ -f $HOME/unitree_ros2/setup.sh ]]; then
    source "$HOME/unitree_ros2/setup.sh" || return 1
fi
export ROS_DOMAIN_ID=${ROS_DOMAIN_ID:-0}
export ROS_LOCALHOST_ONLY=${ROS_LOCALHOST_ONLY:-0}
if [[ -f $palm_repo_dir/install/local_setup.bash ]]; then
    source "$palm_repo_dir/install/local_setup.bash" || return 1
fi
unset palm_repo_dir
