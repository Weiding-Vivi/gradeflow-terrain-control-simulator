cmake_minimum_required(VERSION 3.20)

project(gradeflow_terrain_control_simulator
  VERSION 0.1.0
  LANGUAGES CXX
)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

add_library(gradeflow_terrain_control
  src/GradeController.cpp
  src/TerrainProfile.cpp
)

target_include_directories(gradeflow_terrain_control
  PUBLIC
    ${CMAKE_CURRENT_SOURCE_DIR}/include
)

add_executable(gradeflow_demo src/demo.cpp)
target_link_libraries(gradeflow_demo PRIVATE gradeflow_terrain_control)

add_executable(gradeflow_adapter src/adapter.cpp)
target_link_libraries(gradeflow_adapter PRIVATE gradeflow_terrain_control)

enable_testing()

add_executable(gradeflow_core_tests tests/gradeflow_core_tests.cpp)
target_link_libraries(gradeflow_core_tests PRIVATE gradeflow_terrain_control)
add_test(NAME gradeflow_core_tests COMMAND gradeflow_core_tests)
