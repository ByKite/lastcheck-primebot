from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess
from launch.substitutions import LaunchConfiguration


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument("robot_model", choices=["T1_PRO", "Q1_EXPLORER"]),
        DeclareLaunchArgument("baselines", default_value="/baselines"),
        ExecuteProcess(cmd=["python3", "-m", "lastcheck.bringup", "--once",
                            "--model", LaunchConfiguration("robot_model"),
                            "--baselines", LaunchConfiguration("baselines")], output="screen"),
    ])
