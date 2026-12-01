# PRASA Smart Digital Monitoring System (V5)

**Python 3.14 Compatible | Windows Installation Guide**

## 1. Project Overview

The PRASA Smart Digital Monitoring System (SDMS) is a Python-based application designed to support railway operational monitoring, train movement tracking, and railway signal management.

Version 5 introduces improved compatibility with Python 3.14, simplified dependencies, and enhanced monitoring features.

## 2. System Requirements

Before installing the application, ensure that the following software is available:

- Windows 10 or Windows 11
- Python 3.14 or compatible version
- pip (Python package manager)
- Windows PowerShell
- Web browser (Google Chrome, Microsoft Edge, or Firefox)

### Dependency Information

This version has been optimized for Python 3.14 compatibility.

- Pillow has been removed.
- The `qrcode` package has been removed.
- QR code functionality uses a text-based approach.
- No QR code image-generation library is required.
- The application uses five required Python packages specified in `requirements.txt`.

## 3. Installation and Setup

Follow the instructions below to install and run the application on Windows.

### Step 1: Extract the Project

Extract the project folder to the following recommended directory:

```text
C:\PRASA_V5
```

**Important:** Use a short directory path without spaces. Avoid extracting the project into OneDrive or other synchronized folders to prevent potential file-access issues.

### Step 2: Open PowerShell

1. Navigate to the extracted project folder.
2. Click the File Explorer address bar.
3. Type `powershell`.
4. Press Enter.

PowerShell will open directly inside the project directory.

### Step 3: Create a Virtual Environment

Execute the following command:

```powershell
python -m venv venv
```

This creates an isolated Python environment for the project.

### Step 4: Activate the Virtual Environment

Run:

```powershell
.\venv\Scripts\Activate.ps1
```

Once activated, you should see `(venv)` displayed at the beginning of your PowerShell command line.

**If you encounter an execution policy error:**

Run:

```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

Activate the environment again:

```powershell
.\venv\Scripts\Activate.ps1
```

### Step 5: Install Dependencies

Install the required Python packages:

```powershell
pip install -r requirements.txt
```

The installation should install the five packages specified in the requirements file without requiring Pillow or qrcode.

### Step 6: Reset the Database (Optional)

To remove existing database files and allow the application to initialize a fresh database, execute:

```powershell
Remove-Item -Force *.db -ErrorAction SilentlyContinue
```

**Warning:** This operation deletes matching database files in the current project directory. Back up important data before proceeding.

### Step 7: Start the Application

Run the following command:

```powershell
python app.py
```

The application server should start successfully.

### Step 8: Access the Application

Open your preferred web browser and navigate to:

**Application URL:** http://localhost:5000

The login screen will appear, allowing authorized users to access the relevant application modules.

*Note: Login credentials are intentionally excluded from this documentation. Use the application's authorized account provisioning or administration process.*

## 4. Version 5 Features

### 4.1 Live Train Movement Monitoring

- Interactive railway map displaying train positions.
- Real-time train movement visualization.
- Visual indicators for different train operational states:
  - **Green:** Moving trains.
  - **Red:** Stopped trains.
  - **Orange:** Waiting trains.

### 4.2 Railway Signal Management

- Interactive signal robot controls.
- Red and green signal status indicators.
- Visual representation of signal states.
- Improved monitoring of railway signal operations.

### 4.3 Train Waiting Status and Reasons

The application provides visibility into train waiting conditions, including:

- Waiting at a closed railway signal.
- Waiting for another train to pass.

These indicators help operators understand train movement interruptions and operational delays.

### 4.4 Improved Login Interface

The login interface includes:

- Password visibility toggle (eye icon).
- Clear input functionality (X button).
- Improved user interaction and accessibility.

## 5. Project Execution Summary

For convenience, the following commands can be executed sequentially after opening PowerShell in the project directory:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Then open:

```text
http://localhost:5000
```

**Note:** If the virtual environment already exists, you do not need to create it again. Activate it and continue with the remaining steps.

## 6. Troubleshooting

| Problem | Recommended Solution |
|---|---|
| Python is not recognized | Install Python and ensure it is added to PATH. |
| Virtual environment activation fails | Apply the PowerShell execution policy instructions in Step 4. |
| Package installation fails | Verify your internet connection and run `pip install -r requirements.txt` again. |
| Port 5000 is already in use | Close the other application using the port or configure a different port. |
| Database errors | Back up existing data before considering a database reset. |
| Application does not start | Confirm that the virtual environment is activated and run `python app.py` again. |

## 7. Security and Access Control

The application should only be accessed by authorized users.

Security recommendations:

- Do not publish login credentials in the README or public repositories.
- Keep account credentials confidential.
- Use strong passwords.
- Restrict administrative access to authorized personnel.
- Do not commit database files containing sensitive information to public GitHub repositories.

## 8. Project Information

| Property | Description |
|---|---|
| Project | PRASA Smart Digital Monitoring System |
| Version | V5 |
| Programming Language | Python |
| Python Compatibility | Python 3.14 |
| Application Type | Web-Based Monitoring System |
| Platform | Windows |
| Local Server | Flask application (port 5000) |
| Database | Application-configured database |

---

**PRASA Smart Digital Monitoring System – Version 5**

*Supporting smarter railway operations through digital monitoring, train tracking, and signal management.*
