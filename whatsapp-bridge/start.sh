#!/bin/bash

# WhatsApp Bridge Startup Script
# This script starts the WhatsApp bridge server
# Usage: ./start.sh [RESET]
#   RESET - Optional parameter to reset/resync by clearing WhatsApp session and message databases

cd "$(dirname "$0")"

# Check for RESET parameter
if [ "$1" = "RESET" ]; then
    echo "================================"
    echo "RESET MODE - Clearing databases"
    echo "================================"
    
    # Remove WhatsApp session database (SQLite)
    if [ -f "store/whatsapp.db" ]; then
        echo "Removing WhatsApp session database (store/whatsapp.db)..."
        rm -f store/whatsapp.db
        echo "✓ WhatsApp session cleared"
    else
        echo "No WhatsApp session database found"
    fi
    
    # Load .env to get database configuration
    if [ -f .env ]; then
        source .env
    fi
    
    # Check if using MySQL and clear message tables
    if [ "${DB_ENGINE}" = "mysql" ]; then
        echo ""
        echo "Clearing MySQL message tables..."
        
        # Get MySQL credentials from .env or use defaults
        MYSQL_HOST="${DB_HOST:-localhost}"
        MYSQL_PORT="${DB_PORT:-3306}"
        MYSQL_USER="${DB_USER:-root}"
        MYSQL_PASS="${DB_PASS}"
        MYSQL_DB="${DB_NAME:-whatsapp_bridge}"
        
        # Drop and recreate tables
        if [ -n "$MYSQL_PASS" ]; then
            mysql -h "$MYSQL_HOST" -P "$MYSQL_PORT" -u "$MYSQL_USER" -p"$MYSQL_PASS" "$MYSQL_DB" <<EOF
DROP TABLE IF EXISTS ft_messages;
DROP TABLE IF EXISTS di_chats;
EOF
            echo "✓ MySQL tables cleared"
            
            # Recreate tables
            echo "Recreating MySQL tables..."
            mysql -h "$MYSQL_HOST" -P "$MYSQL_PORT" -u "$MYSQL_USER" -p"$MYSQL_PASS" "$MYSQL_DB" < etc/mysql.sql
            echo "✓ MySQL tables recreated"
        else
            echo "Error: MySQL password not set in .env"
            exit 1
        fi
    elif [ "${DB_ENGINE}" = "sqlite" ]; then
        echo ""
        echo "Clearing SQLite message database..."
        if [ -f "store/messages.db" ]; then
            rm -f store/messages.db
            echo "✓ SQLite message database cleared"
        else
            echo "No SQLite message database found"
        fi
    fi
    
    echo ""
    echo "================================"
    echo "Reset complete! You will need to scan QR code again."
    echo "================================"
    echo ""
fi

# Create logs directory if it doesn't exist
mkdir -p logs

# Log file with timestamp
LOG_FILE="logs/whatsapp-bridge-$(date +%Y%m%d-%H%M%S).log"

echo "Starting WhatsApp Bridge..."
echo "================================"
echo "Log file: $LOG_FILE"

# Check if Go is installed
if ! command -v go &> /dev/null; then
    echo "Error: Go is not installed"
    echo "Please install Go: sudo snap install go --classic"
    exit 1
fi

# Check if .env file exists, if not create from example
if [ ! -f .env ]; then
    if [ -f .env.example ]; then
        echo "Creating .env file from .env.example..."
        cp .env.example .env
        echo "You can customize device name in .env file"
    fi
fi

# Run the application
echo "Running WhatsApp bridge..."
echo "================================"
echo ""
echo "IMPORTANT: QR code will appear below. Scan it with WhatsApp to connect."
echo "All output is being saved to: $LOG_FILE"
echo ""

# Run and show output in terminal while also saving to log file
go run main.go 2>&1 | tee "$LOG_FILE"
