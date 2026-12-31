#!/usr/bin/env python3
"""
CircuitPython Code Deployment Utility
Deploys CircuitPython code to ESP32 via serial REPL
"""
import serial
import time
import os
import sys

def list_circuitpython_files(base_dir):
    """List available CircuitPython code files"""
    cp_dir = os.path.join(base_dir, 'circuitpython')
    if not os.path.exists(cp_dir):
        print(f"Error: CircuitPython directory not found at {cp_dir}")
        return []
    
    files = [f for f in os.listdir(cp_dir) if f.endswith('.py')]
    return sorted(files)

def _upload_file(ser, local_path, remote_path):
    """Upload a local UTF-8 Python file to the CircuitPython device via REPL."""
    with open(local_path, 'r', encoding='utf-8') as f:
        code_content = f.read()

    while ser.in_waiting:
        ser.read(ser.in_waiting)

    print(f"Writing {os.path.basename(local_path)} to {remote_path}...")
    ser.write(f"with open('{remote_path}', 'w') as f:\r\n".encode('utf-8'))
    time.sleep(0.2)

    line_count = 0
    for line in code_content.splitlines():
        escaped = line.replace('\\', '\\\\').replace("'", "\\'").replace('\r', '\\r')
        cmd = f"    f.write('{escaped}\\n')\r\n"
        ser.write(cmd.encode('utf-8'))
        time.sleep(0.02)  # Small delay to prevent buffer overflow
        line_count += 1

        if line_count % 50 == 0:
            print(f"  Written {line_count} lines...")

    print(f"  Written {line_count} lines total")
    ser.write(b"\r\n")
    time.sleep(0.5)


def deploy_code(port, code_file_path, monitor_duration=10):
    """Deploy CircuitPython code and parser modules to a CircuitPython board."""
    ser = None
    try:
        # Verify the target file exists before opening serial port
        with open(code_file_path, 'r', encoding='utf-8'):
            pass

        # Open serial connection
        ser = serial.Serial(port, 115200, timeout=2)
        print(f"Connected to {port}")
        print(f"Deploying: {os.path.basename(code_file_path)}")

        # Stop current program with Ctrl+C
        ser.write(b'\x03\r')
        time.sleep(0.5)

        # Clear input buffer
        while ser.in_waiting:
            ser.read(ser.in_waiting)

        # Upload helpers beside code.py, or update one selected helper in isolation.
        selected_name = os.path.basename(code_file_path)
        helpers = ("ld2450.py", "presence.py")
        if selected_name in helpers:
            _upload_file(ser, code_file_path, "/" + selected_name)
        else:
            for helper in helpers:
                path = os.path.join(os.path.dirname(code_file_path), helper)
                if os.path.isfile(path):
                    _upload_file(ser, path, "/" + helper)
            _upload_file(ser, code_file_path, '/code.py')

        # Reload with Ctrl+D
        print("Reloading ESP32...")
        ser.write(b'\x04')
        time.sleep(3)

        # Monitor output
        print("\n" + "="*60)
        print("Radar Output (monitoring for {} seconds):".format(monitor_duration))
        print("="*60)

        start_time = time.time()
        while time.time() - start_time < monitor_duration:
            if ser.in_waiting:
                line = ser.readline().decode('utf-8', errors='ignore').strip()
                if line:
                    print(line)
            else:
                time.sleep(0.01)

        print("="*60)
        print("\nDeployment complete!")
        print("Wave your hand in front of the radar to test detection")
        return True

    except FileNotFoundError:
        print(f"Error: Code file not found at {code_file_path}")
        return False
    except serial.SerialException as e:
        print(f"Error: Serial connection failed - {e}")
        print("Check that:")
        print("  - The ESP32 is connected")
        print("  - The COM port is correct")
        print("  - No other program is using the port")
        return False
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        if ser is not None and ser.is_open:
            ser.close()

def main():
    """Main deployment workflow"""
    print("="*60)
    print("CircuitPython Deployment Tool")
    print("="*60)
    
    # Get base directory (one level up from utils)
    script_dir = os.path.dirname(os.path.abspath(__file__))
    base_dir = os.path.dirname(script_dir)
    
    # List available code files
    files = list_circuitpython_files(base_dir)
    if not files:
        print("No CircuitPython files found!")
        return 1
    
    print("\nAvailable CircuitPython files:")
    for i, f in enumerate(files, 1):
        print(f"  {i}. {f}")
    
    # Select file
    while True:
        try:
            choice = input(f"\nSelect file (1-{len(files)}): ").strip()
            idx = int(choice) - 1
            if 0 <= idx < len(files):
                selected_file = files[idx]
                break
            print(f"Please enter a number between 1 and {len(files)}")
        except ValueError:
            print("Please enter a valid number")
        except KeyboardInterrupt:
            print("\n\nCancelled")
            return 0
    
    # Get serial port (supports Windows COM5, Linux /dev/ttyACM0, macOS /dev/cu.usbmodem*)
    port = input("\nEnter serial port (e.g., COM5 or /dev/ttyACM0): ").strip()
    if port.isdigit():
        port = "COM" + port
    
    # Get monitoring duration
    try:
        duration = input("\nMonitor duration in seconds (default: 10): ").strip()
        duration = int(duration) if duration else 10
    except ValueError:
        duration = 10
    
    # Deploy
    print()
    code_file_path = os.path.join(base_dir, 'circuitpython', selected_file)
    success = deploy_code(port, code_file_path, duration)
    
    return 0 if success else 1

if __name__ == "__main__":
    sys.exit(main())
