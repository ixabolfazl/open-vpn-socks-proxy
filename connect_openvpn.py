#!/usr/bin/env python3
"""
OpenVPN CLI Client
Simple CLI script to connect to OpenVPN with automatic reconnection
"""

import subprocess
import sys
import os
import time
import re


class OpenVPNClient:
    def __init__(self, config_file, username=None, password=None):
        self.config_file = config_file
        self.username = username
        self.password = password
        self.process = None
        self.auth_file = None

        if username and password:
            self.auth_file = "/tmp/openvpn_auth.txt"
            try:
                with open(self.auth_file, "w") as f:
                    f.write(f"{username}\n{password}\n")
                os.chmod(self.auth_file, 0o600)
                self.log(f"Created temporary auth file", "DEBUG")
            except Exception as e:
                self.log(f"Failed to create auth file: {e}", "ERROR")
                self.auth_file = None

    def log(self, message, prefix="INFO"):
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        print(f"[{timestamp}] [{prefix}] {message}", flush=True)

    def _prepare_config(self, output_path):
        try:
            with open(self.config_file, "r") as f:
                lines = f.readlines()

            cleaned_lines = []
            for line in lines:
                line_strip = line.strip()
                if line_strip.startswith("block-outside-dns"):
                    continue
                if "setenv opt block-outside-dns" in line_strip:
                    continue
                if line_strip.startswith("auth-user-pass"):
                    continue
                cleaned_lines.append(line)

            if self.auth_file and os.path.exists(self.auth_file):
                cleaned_lines.append(f"auth-user-pass {self.auth_file}\n")
                self.log(f"Using auth file: {self.auth_file}", "INFO")

            with open(output_path, "w") as f:
                f.writelines(cleaned_lines)

            self.log(f"Prepared config written to: {output_path}", "DEBUG")

        except Exception as e:
            self.log(f"Error preparing config: {e}", "ERROR")
            raise

    def connect(self):
        try:
            self.log(f"Starting connection with config: {self.config_file}", "INFO")

            tmp_config = "/tmp/openvpn_config.ovpn"
            self._prepare_config(tmp_config)

            cmd = [
                "openvpn",
                "--config",
                tmp_config,
                "--auth-nocache",
                "--script-security",
                "2",
                "--route-delay",
                "2",
            ]

            self.log(f"Executing: {' '.join(cmd)}", "DEBUG")

            self.process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                universal_newlines=True,
            )

            connected = False
            connection_logged = False
            has_errors = False
            has_ip_assigned = False
            has_route_add = False

            for line in iter(self.process.stdout.readline, ""):
                if not line:
                    break

                line = line.strip()
                if line:
                    self.log(line, "VPN")

                if "Preserving previous TUN/TAP instance" in line:
                    if connected:
                        self.log(
                            "Connection dropped, attempting to reconnect...", "WARNING"
                        )
                        connected = False
                        connection_logged = False

                if "/sbin/ip addr add" in line and "dev tun" in line:
                    has_ip_assigned = True
                    ip_match = re.search(r"(\d+\.\d+\.\d+\.\d+/\d+)", line)
                    if ip_match:
                        self.log(f"IP address assigned: {ip_match.group(1)}", "INFO")

                if "ifconfig" in line.lower() and re.search(
                    r"\d+\.\d+\.\d+\.\d+", line
                ):
                    has_ip_assigned = True

                if (
                    "/sbin/ip route add" in line
                    and "via" in line
                    and "ERROR" not in line
                ):
                    has_route_add = True

                if "ERROR:" in line and "route" in line.lower():
                    has_errors = True
                    self.log(
                        "Detected routing error - connection may not be fully functional",
                        "WARNING",
                    )

                if "Initialization Sequence Completed" in line:
                    if not connection_logged:
                        if has_ip_assigned and has_route_add and not has_errors:
                            self.log(
                                "VPN connection established successfully!", "SUCCESS"
                            )
                            connection_logged = True
                            connected = True
                        elif has_errors:
                            self.log(
                                "Connection completed but with routing errors - not functional",
                                "ERROR",
                            )
                            connection_logged = True
                            return None
                        elif not has_ip_assigned:
                            self.log(
                                "Connection completed but no IP assigned - connection failed",
                                "ERROR",
                            )
                            connection_logged = True
                            return None
                        elif not has_route_add:
                            self.log(
                                "Connection completed but routes not added - checking...",
                                "WARNING",
                            )
                            time.sleep(2)

                elif "AUTH_FAILED" in line or "auth-failure" in line.lower():
                    self.log("Authentication failed!", "ERROR")
                    return False

                elif (
                    "connection refused" in line.lower()
                    or "could not connect" in line.lower()
                ):
                    self.log("Connection refused by server", "ERROR")
                    return None

                elif "Network unreachable" in line or "read TCPv4_CLIENT" in line:
                    if connected:
                        self.log(
                            "Network became unreachable - connection lost", "WARNING"
                        )
                    else:
                        self.log("Network unreachable error detected", "WARNING")

                elif "Connection reset, restarting" in line:
                    self.log("Connection reset detected by OpenVPN", "WARNING")
                    if connected:
                        self.log(
                            "VPN connection lost, OpenVPN will reconnect automatically",
                            "WARNING",
                        )
                        connected = False
                        connection_logged = False
                        has_ip_assigned = False
                        has_route_add = False
                        has_errors = False

                elif "SIGUSR1" in line and "soft" in line:
                    self.log("OpenVPN received soft restart signal", "INFO")
                    if connected:
                        self.log("Connection will be reestablished", "INFO")
                    connected = False
                    connection_logged = False
                    has_ip_assigned = False
                    has_route_add = False
                    has_errors = False

                elif "Restart pause" in line:
                    if connected:
                        self.log("OpenVPN is restarting connection internally", "INFO")
                    connected = False
                    connection_logged = False
                    has_ip_assigned = False
                    has_route_add = False
                    has_errors = False

                if self.process.poll() is not None:
                    break

            return_code = self.process.wait()

            if return_code != 0 and not connected:
                self.log(f"Process exited with code {return_code}", "ERROR")
                return None

            return True

        except FileNotFoundError:
            self.log("openvpn not found. Please install it first.", "ERROR")
            self.log(
                "Install with: apt-get install openvpn (Debian/Ubuntu) or apk add openvpn (Alpine)",
                "ERROR",
            )
            return False
        except Exception as e:
            self.log(f"Connection failed: {str(e)}", "ERROR")
            return None

    def disconnect(self):
        if self.process and self.process.poll() is None:
            self.log("Disconnecting VPN...", "INFO")
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
            self.log("VPN disconnected", "INFO")


def find_ovpn_config(directory="/app/config"):
    try:
        for file in os.listdir(directory):
            if file.endswith(".ovpn"):
                return os.path.join(directory, file)
    except Exception:
        pass
    return None


def main():
    print("=" * 60)
    print("OpenVPN Client")
    print("=" * 60)
    print()

    username = os.getenv("VPN_USERNAME")
    password = os.getenv("VPN_PASSWORD")

    config_file = find_ovpn_config("/app/config")
    if not config_file:
        print(
            "ERROR: No .ovpn config file found! Place a .ovpn file in config directory"
        )
        print()

        sys.exit(1)

    if not os.path.exists(config_file):
        print(f"ERROR: Config file not found: {config_file}")
        sys.exit(1)

    print(f"Using config file: {config_file}")

    if username and password:
        print(f"Using credentials from environment variables")
        print(f"Username: {username}")
    else:
        print(
            "Note: No credentials in environment. Make sure they're in the .ovpn file"
        )

    print()

    retry_count = 0
    max_retries = int(os.getenv("MAX_RETRIES", "999"))
    retry_delay = int(os.getenv("RETRY_DELAY", "5"))

    print(f"Configuration:")
    print(f"  Max Retries: {max_retries}")
    print(f"  Retry Delay: {retry_delay}s")
    print()

    while retry_count < max_retries:
        try:
            if retry_count > 0:
                print()
                print("=" * 60)
                print(f"Reconnection attempt {retry_count}/{max_retries}")
                print(f"Waiting {retry_delay} seconds before reconnecting...")
                print("=" * 60)
                time.sleep(retry_delay)

            client = OpenVPNClient(config_file, username, password)

            result = client.connect()

            if result is False:
                print()
                print("Authentication failed. Please check your credentials.")
                sys.exit(1)

            print()
            print("VPN connection ended. Attempting to reconnect...")
            retry_count += 1

        except KeyboardInterrupt:
            print("\n\nReceived interrupt signal")
            if "client" in locals():
                client.disconnect()
            sys.exit(0)
        except Exception as e:
            print(f"\nUnexpected error: {e}")
            retry_count += 1
            if retry_count < max_retries:
                print(f"Retrying in {retry_delay} seconds...")
                time.sleep(retry_delay)
            else:
                sys.exit(1)

    print()
    print(f"Maximum retry attempts ({max_retries}) reached. Exiting.")
    sys.exit(1)


if __name__ == "__main__":
    main()
