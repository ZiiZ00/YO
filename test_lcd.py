#!/usr/bin/env python3
"""
Test script for I2C LCD on Raspberry Pi 4
Run this to verify LCD wiring before running the main detector
"""

import time
import sys

print("=" * 60)
print("LCD Test - I2C")
print("Textile Defect Detection System")
print("Raspberry Pi 4 64-bit")
print("=" * 60)

# Check I2C devices first
print("\nScanning I2C bus...")
try:
    import smbus2
    bus = smbus2.SMBus(1)
    devices = []
    for addr in range(0x03, 0x78):
        try:
            bus.read_byte(addr)
            devices.append(hex(addr))
        except:
            pass
    bus.close()
    
    if devices:
        print(f"✓ I2C devices found: {', '.join(devices)}")
    else:
        print("⚠ No I2C devices found!")
        print("  Check wiring:")
        print("  - SDA -> GPIO2 (Pin 3)")
        print("  - SCL -> GPIO3 (Pin 5)")
        print("  - VCC -> 5V")
        print("  - GND -> GND")
except ImportError:
    print("⚠ smbus2 not installed")
    print("  Install with: pip install smbus2")
except Exception as e:
    print(f"⚠ I2C scan error: {e}")

# Test LCD
print("\nTesting LCD...")
try:
    from RPLCD.i2c import CharLCD
    print("✓ RPLCD library loaded")
except ImportError:
    print("✗ RPLCD not available")
    print("  Install with: pip install RPLCD")
    sys.exit(1)

# Common LCD I2C addresses
LCD_ADDRESSES = [0x27, 0x3F, 0x20, 0x38]

lcd = None
for addr in LCD_ADDRESSES:
    try:
        print(f"\nTrying LCD at address 0x{addr:02X}...")
        lcd = CharLCD(
            i2c_expander='PCF8574',
            address=addr,
            port=1,
            cols=16,
            rows=2,
            dotsize=8,
            charmap='A02',
            auto_linebreaks=True
        )
        print(f"✓ LCD found at 0x{addr:02X}")
        break
    except Exception as e:
        print(f"  Not at 0x{addr:02X}: {e}")
        continue

if lcd is None:
    print("\n✗ LCD not found at any common address!")
    print("  Check wiring and I2C address")
    sys.exit(1)

try:
    print("\n" + "=" * 60)
    print("Starting LCD test...")
    print("=" * 60 + "\n")
    
    # Clear and show test message
    lcd.clear()
    lcd.write_string("Textile Defect")
    lcd.crlf()
    lcd.write_string("Detection Test")
    print("Displaying: 'Textile Defect' / 'Detection Test'")
    time.sleep(2)
    
    # Show defect simulation
    lcd.clear()
    lcd.write_string("DEFECT: hole")
    lcd.crlf()
    lcd.write_string("Conf:85% N:1")
    print("Displaying: 'DEFECT: hole' / 'Conf:85% N:1'")
    time.sleep(2)
    
    # Show no defect
    lcd.clear()
    lcd.write_string("No Defects")
    lcd.crlf()
    lcd.write_string("FPS:30 T:70%")
    print("Displaying: 'No Defects' / 'FPS:30 T:70%'")
    time.sleep(2)
    
    # Show ready message
    lcd.clear()
    lcd.write_string("System Ready")
    lcd.crlf()
    lcd.write_string("Test Complete!")
    print("Displaying: 'System Ready' / 'Test Complete!'")
    
    print("\n" + "=" * 60)
    print("✓ LCD test PASSED!")
    print(f"  LCD is working correctly at address 0x{addr:02X}")
    print("=" * 60)
    
except KeyboardInterrupt:
    print("\n\nTest interrupted by user")
except Exception as e:
    print(f"\n✗ LCD test FAILED: {e}")
    sys.exit(1)
