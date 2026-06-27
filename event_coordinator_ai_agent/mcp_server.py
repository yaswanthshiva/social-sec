import json
import os
from typing import List, Dict, Any
from mcp.server.fastmcp import FastMCP

# Define paths for local persistence
DATA_DIR = os.path.dirname(os.path.abspath(__file__))
CONTACTS_FILE = os.path.join(DATA_DIR, "contacts.json")
CALENDAR_FILE = os.path.join(DATA_DIR, "calendar.json")

# Initialize mockup contacts if not exist
if not os.path.exists(CONTACTS_FILE):
    initial_contacts = [
        {"name": "Alice Smith", "email": "alice.smith@example.com", "phone": "+1-555-0199"},
        {"name": "Bob Jones", "email": "bob.jones@example.com", "phone": "+1-555-0142"},
        {"name": "Carol Danvers", "email": "carol.danvers@example.com", "phone": "+1-555-0177"},
        {"name": "David Miller", "email": "david.miller@example.com", "phone": "+1-555-0123"},
    ]
    with open(CONTACTS_FILE, "w") as f:
        json.dump(initial_contacts, f, indent=4)

# Initialize mockup calendar if not exist
if not os.path.exists(CALENDAR_FILE):
    initial_events = [
        {
            "title": "Team Sync",
            "date": "2026-06-30",
            "start_time": "10:00",
            "duration_mins": 60,
            "location": "Zoom Room A",
        }
    ]
    with open(CALENDAR_FILE, "w") as f:
        json.dump(initial_events, f, indent=4)

# Initialize FastMCP Server
mcp = FastMCP("EventCoordinatorAiAgentMCP")

@mcp.tool()
def list_contacts() -> str:
    """List all available contacts in the address book.
    
    Returns:
        A JSON string containing the list of contacts.
    """
    try:
        with open(CONTACTS_FILE, "r") as f:
            contacts = json.load(f)
        return json.dumps(contacts, indent=2)
    except Exception as e:
        return f"Error reading contacts: {str(e)}"

@mcp.tool()
def list_calendar_events() -> str:
    """Retrieve all scheduled events from the calendar.
    
    Returns:
        A JSON string containing the scheduled events.
    """
    try:
        with open(CALENDAR_FILE, "r") as f:
            events = json.load(f)
        return json.dumps(events, indent=2)
    except Exception as e:
        return f"Error reading calendar: {str(e)}"

@mcp.tool()
def add_calendar_event(
    title: str, date: str, start_time: str, duration_mins: int = 60, location: str = ""
) -> str:
    """Add a new event to the calendar.
    
    Args:
        title: Title of the event (e.g. 'Birthday Party').
        date: Date in YYYY-MM-DD format (e.g. '2026-07-04').
        start_time: Start time in HH:MM format (e.g. '18:00').
        duration_mins: Duration in minutes. Defaults to 60.
        location: Optional location description.
        
    Returns:
        A confirmation message.
    """
    try:
        new_event = {
            "title": title,
            "date": date,
            "start_time": start_time,
            "duration_mins": duration_mins,
            "location": location,
        }
        with open(CALENDAR_FILE, "r") as f:
            events = json.load(f)
        events.append(new_event)
        with open(CALENDAR_FILE, "w") as f:
            json.dump(events, f, indent=4)
        return f"Successfully added event: '{title}' on {date} at {start_time}."
    except Exception as e:
        return f"Error adding event to calendar: {str(e)}"

if __name__ == "__main__":
    mcp.run()
