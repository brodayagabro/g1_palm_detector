cmake_minimum_required(VERSION 3.8)
project(g1_palm_detector NONE)

# The ROS node and ament use Ubuntu's Python. Only the MediaPipe worker uses Conda.
set(Python3_EXECUTABLE "/usr/bin/python3")
find_package(ament_cmake REQUIRED)

install(PROGRAMS palm_node.py DESTINATION lib/${PROJECT_NAME})
install(FILES
  aligned_rgbd.py g1_geometry.py live_palm.py palm.py ros_rgbd_capture.py waist_live.py
  DESTINATION lib/${PROJECT_NAME})
install(FILES launch/palm.launch.py DESTINATION share/${PROJECT_NAME}/launch)

ament_package()
