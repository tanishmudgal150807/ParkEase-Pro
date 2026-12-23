# ParkEase Pro | Smart Parking Management System

A Python-based desktop application designed to simplify parking management through vehicle registration, parking slot booking, payment tracking and secure parking passes.

## Features

- Real-time parking dashboard
- Management of 12 parking slots
- Vehicle registration and slot allocation
- Parking booking and duration tracking
- Payment calculation at ₹20 per hour
- Parking pass generation with PIN-based security
- SQLite database integration
- Custom desktop interface using CustomTkinter

## Tech Stack

- **Language:** Python
- **GUI:** CustomTkinter, Tkinter
- **Database:** SQLite
- **Security:** Hashlib / HMAC
- **Development Environment:** Visual Studio Code

## Project Structure

```text
SmartParkingSystem/
│
├── main.py
├── reset_pin.py
├── requirements.txt
├── .gitignore
└── README.md
```

## Installation and Setup

1. Clone the repository:

```bash
git clone https://github.com/tanishmudgal150807/ParkEase-Pro.git
```

2. Navigate into the project directory:

```bash
cd ParkEase-Pro
```

3. Install dependencies:

```bash
pip install -r requirements.txt
```

4. Run the application:

```bash
python main.py
```

## Database

The application uses SQLite for storing parking-related information. The database is created locally when the application initializes, if it does not already exist.

## Application Screenshots

### 1. Dashboard
![ParkEase Pro Dashboard](screenshots/dashboardparkease.png)

### 2. Vehicle Registration and Slot Booking
![ParkEase Pro Booking](screenshots/booking.png)

### 3. Parking Pass and Payment
![ParkEase Pro Parking Pass](screenshots/parking-pass.png)


## Author

**Tanish Mudgal**

- GitHub: https://github.com/tanishmudgal150807
- LinkedIn: https://in.linkedin.com/in/tanish-mudgal-98a4903b9
- Email: tanishmudgal845@gmail.com