import threading
import rclpy
from rclpy.node import Node
from std_msgs.msg import String  # Match this to your robot's actual topic message type
import nclib

class RobotApiBridge(Node):
    def __init__(self):
        super().__init__('robot_api_bridge')

        self.latest_robot_info = ""
        
        # 1. PUBLISHER: Broadcasts combined data on /robot_info
        self.status_pub = self.create_publisher(String, '/robot_status', 10)
        
        # 2. SUBSCRIBER: Listens live to the robot base's status topic
        self.status_sub = self.create_subscription(String, '/robot_info', self.status_callback, 10)
        
        self.get_logger().info('Live Robot API Bridge initialized and listening.')

    def status_callback(self, msg):
        # This function executes automatically every time a command is published
        self.latest_robot_info = msg.data.strip()
        self.get_logger().info(f'Live update captured: "{self.latest_robot_info}"')

        # Trigger the worker if either valid command is received
        if self.latest_robot_info in ["robot info", "robot status", "markers", "markers info"]:
            threading.Thread(target=self.tcp_request_worker, daemon=True).start()

    def tcp_request_worker(self):
        # Capture command locally to handle thread safety
        current_command = self.latest_robot_info

        # Dynamically choose the TCP payload based on the command received
        if current_command == "robot info":
            api_command = b"/api/robot_info"
        elif current_command == "robot status":
            api_command = b"/api/robot_status"
        elif current_command == "markers":
            api_command = b"/api/markers/count"
        elif current_command == "markers info":
            api_command = b"/api/markers/query_list"
        else:
            return
        
        try:
            # 1. Establish a TCP stream connection
            with nclib.Netcat(('192.168.10.10', 31001)) as nc:
                nc.settimeout(5.0)

                # 2. Write the dynamic command to the netcat server stream
                nc.write(api_command)

                # 3. Read stream response until it's finished or hits EOF
                response_bytes = nc.recv_all(timeout=5.0)
            
                if response_bytes:
                    response_data = response_bytes.decode('utf-8', errors='ignore').strip()
                else:
                    response_data = "Error: Robot TCP server returned no data (timeout)"

                # 4. Publish to the single ROS2 publisher topic
                response_msg = String()
                response_msg.data = response_data
                self.status_pub.publish(response_msg)
                self.get_logger().info(f"TCP data published for '{current_command}': {response_data}")
                
        except Exception as e:
            self.get_logger().error(f"nclib connection failed: {str(e)}")
            error_msg = String(data="Error: netcat server unreachable")
            self.status_pub.publish(error_msg)

def main(args=None):
    rclpy.init(args=args)
    node = RobotApiBridge()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()
