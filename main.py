import os
import sys
import subprocess
import time
import urllib.request
import webbrowser

def wait_for_url(url, timeout=30):
    start = time.time()
    while time.time() - start < timeout:
        try:
            # Request URL; any HTTP response code (including errors) indicates the port is active
            with urllib.request.urlopen(url, timeout=1.0) as conn:
                return True
        except urllib.error.HTTPError:
            return True
        except Exception:
            pass
        time.sleep(0.5)
    return False

def main():
    print("RFQ Cost Estimation System Starting...\n")
    
    root_dir = os.path.dirname(os.path.abspath(__file__))
    backend_dir = os.path.join(root_dir, "backend")
    frontend_dir = os.path.join(root_dir, "frontend")
    
    backend_python = os.path.join(backend_dir, "venv", "Scripts", "python.exe")
    if not os.path.exists(backend_python):
        print(f"Error: Python executable not found at {backend_python}")
        sys.exit(1)
        
    print("Starting Backend server...")
    backend_cmd = [backend_python, "-m", "uvicorn", "main:app", "--reload"]
    try:
        backend_proc = subprocess.Popen(
            backend_cmd,
            cwd=backend_dir,
        )
    except Exception as e:
        print("Backend startup failed.")
        print(f"Details: {e}")
        sys.exit(1)
        
    # Wait for backend
    print("Waiting for Backend to respond on http://localhost:8000...")
    if not wait_for_url("http://localhost:8000"):
        print("Backend startup failed.")
        backend_proc.terminate()
        sys.exit(1)
        
    print("Backend started successfully.")
    
    print("\nStarting Frontend server...")
    try:
        # Using shell=True on Windows is required to locate and run the npm command
        frontend_proc = subprocess.Popen(
            "npm run dev",
            shell=True,
            cwd=frontend_dir,
        )
    except Exception as e:
        print("Frontend startup failed.")
        print(f"Details: {e}")
        backend_proc.terminate()
        sys.exit(1)
        
    # Wait for frontend
    print("Waiting for Frontend to respond on http://localhost:5173...")
    if not wait_for_url("http://localhost:5173"):
        print("Frontend startup failed.")
        backend_proc.terminate()
        frontend_proc.terminate()
        sys.exit(1)
        
    print("Frontend started successfully.")
    
    print("\n" + "="*50)
    print("Backend:")
    print("http://localhost:8000")
    print("\nSwagger:")
    print("http://localhost:8000/docs")
    print("\nFrontend:")
    print("http://localhost:5173/dashboard")
    print("="*50 + "\n")
    
    # Open browser tabs
    try:
        print("Opening browser tabs...")
        webbrowser.open("http://localhost:5173/dashboard")
        time.sleep(0.5)
        webbrowser.open("http://localhost:8000/docs")
    except Exception as e:
        print(f"Warning: Failed to open browser tabs automatically: {e}")
        
    print("\nPress Ctrl+C to terminate both servers.")
    try:
        while True:
            # Check if processes are still running
            backend_status = backend_proc.poll()
            frontend_status = frontend_proc.poll()
            if backend_status is not None:
                print(f"Backend exited unexpectedly with code {backend_status}")
                break
            if frontend_status is not None:
                print(f"Frontend exited unexpectedly with code {frontend_status}")
                break
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nShutting down backend and frontend...")
    finally:
        # Terminate processes
        try:
            backend_proc.terminate()
            backend_proc.wait(timeout=2)
        except Exception:
            pass
            
        try:
            frontend_proc.terminate()
            frontend_proc.wait(timeout=2)
        except Exception:
            pass
        print("Servers stopped.")

if __name__ == "__main__":
    main()
