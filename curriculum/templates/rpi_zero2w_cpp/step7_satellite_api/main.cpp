// Step 7 (Raspberry Pi Zero 2 W C++): POSIX HTTP Satellite API Server (Port 80)
#include <arpa/inet.h>
#include <cstring>
#include <iostream>
#include <netinet/in.h>
#include <sstream>
#include <string>
#include <sys/socket.h>
#include <unistd.h>

int servo1Angle = 90, servo2Angle = 90;
int motors[3] = {0, 0, 0};

std::string buildStatusJson() {
  std::ostringstream ss;
  ss << "{\"device\":\"Raspberry Pi Zero 2 W (C++)\","
     << "\"servos\":{\"servo1\":" << servo1Angle << ",\"servo2\":" << servo2Angle << "},"
     << "\"motors\":{\"M1\":" << motors[0] << ",\"M2\":" << motors[1] << ",\"M3\":" << motors[2] << "},"
     << "\"imu\":{\"connected\":false,\"heading\":0.0,\"roll\":0.0,\"pitch\":0.0},"
     << "\"config\":{\"imuIntervalMs\":250,\"servoMoveIntervalMs\":25}}";
  return ss.str();
}

int main() {
  int srv = socket(AF_INET, SOCK_STREAM, 0);
  int opt = 1;
  setsockopt(srv, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));

  sockaddr_in addr{};
  addr.sin_family = AF_INET;
  addr.sin_addr.s_addr = INADDR_ANY;
  addr.sin_port = htons(80);
  if (bind(srv, (sockaddr*)&addr, sizeof(addr)) < 0) {
    std::cerr << "Bind failed on port 80 (run with sudo)." << std::endl;
    return 1;
  }
  listen(srv, 8);
  std::cout << "Satellite API server online on port 80!" << std::endl;

  while (true) {
    int client = accept(srv, nullptr, nullptr);
    if (client < 0) continue;
    char buf[2048]{};
    read(client, buf, sizeof(buf) - 1);
    std::string req(buf);
    std::string body = buildStatusJson();
    if (req.find("POST /api/estop") == 0) {
      motors[0] = motors[1] = motors[2] = 0;
      body = "{\"estop\":true}";
    }
    std::ostringstream resp;
    resp << "HTTP/1.1 200 OK\r\n"
         << "Content-Type: application/json\r\n"
         << "Access-Control-Allow-Origin: *\r\n"
         << "Access-Control-Allow-Methods: GET, POST, OPTIONS\r\n"
         << "Access-Control-Allow-Headers: Content-Type\r\n"
         << "Content-Length: " << body.size() << "\r\n\r\n"
         << body;
    std::string out = resp.str();
    send(client, out.c_str(), out.size(), 0);
    close(client);
  }
  return 0;
}
