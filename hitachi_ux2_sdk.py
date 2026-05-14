import socket
import time
import logging
from datetime import datetime
from typing import Optional, Dict


# ─────────────────────────────────────────────────────────────────
# Protocol control codes
# Per Communication User's Manual (Serial), Section 1.3 & 1.4
# ─────────────────────────────────────────────────────────────────
ENQ  = 0x05   # Enquiry  - host requests permission to send
ACK  = 0x06   # Acknowledge - printer ready / success
NAK  = 0x15   # Negative ACK - error or not ready
STX  = 0x02   # Start of Text
ETX  = 0x03   # End of Text
DLE  = 0x10   # Data Link Escape - precedes print item number
ESC2 = 0x1F   # Escape 2 - special command prefix
DC2  = 0x12   # DC2 - retransmit request
SI   = 0x0F   # Shift-in  (begin 2-byte section in 1-byte mode)
SO   = 0x0E   # Shift-out (end   2-byte section in 1-byte mode)

# Remote operation command bytes (Section 1.3.9-2)
REMOTE_INK_START   = 0x31   # Start ink ejection
REMOTE_INK_STOP    = 0x32   # Stop ink ejection
REMOTE_DEFLECT_ON  = 0x33   # Deflection voltage ON
REMOTE_DEFLECT_OFF = 0x34   # Deflection voltage OFF
REMOTE_ERROR_RESET = 0x35   # Reset error

# On/Off-line command bytes (Section 1.3.8)
ONLINE_CMD  = 0x31
OFFLINE_CMD = 0x32

# Header bytes for ESC2-prefixed commands (Section 1.4.2 Header Table)
HDR_PRINT_RECALL   = 0x20   # Print data recall
HDR_PRINT_REGISTER = 0x21   # Print data registration
HDR_PRINT_COND     = 0x22   # Print conditions
HDR_ONLINE         = 0x24   # On/off-line control
HDR_REMOTE_OP      = 0x25   # Remote operation
HDR_TIME_CTRL      = 0x26   # Time control
HDR_USER_PATTERN   = 0x27   # User pattern character
HDR_FREE_LAYOUT    = 0x28   # Free layout
HDR_CAL_COUNT      = 0x29   # Calendar / count conditions
HDR_COUNT_RESET    = 0x29   # Count reset (same header, different sub-cmd)
HDR_ITEM_DELETE    = 0x2B   # Print item deletion
HDR_ITEM_COUNT     = 0x7B   # Number-of-items specifying mode

# ─────────────────────────────────────────────────────────────────
# Item number -> protocol byte lookup (Section 1.3.2-2)
# Item 1 = 0x31, item 2 = 0x32, ... item 10 = 0x3A, etc.
# ─────────────────────────────────────────────────────────────────
_ITEM_CODES = [
    0x31, 0x32, 0x33, 0x34, 0x35, 0x36, 0x37, 0x38, 0x39, 0x3A,  # 1-10
    0x3B, 0x3C, 0x3D, 0x3E, 0x3F, 0x40, 0x41, 0x42, 0x43, 0x44,  # 11-20
    0x45, 0x46, 0x47, 0x48, 0x49, 0x4A, 0x4B, 0x4C, 0x4D, 0x4E,  # 21-30
    0x4F, 0x50, 0x51, 0x52, 0x53, 0x54, 0x55, 0x56, 0x57, 0x58,  # 31-40
    0x59, 0x5A, 0x5B, 0x5C, 0x5D, 0x5E, 0x5F, 0x60, 0x61, 0x62,  # 41-50
]

def item_code(item_number: int) -> int:
    """Return the protocol byte for a given print item number (1-based)."""
    if not 1 <= item_number <= len(_ITEM_CODES):
        raise ValueError(
            f"Item number must be 1-{len(_ITEM_CODES)}, got {item_number}"
        )
    return _ITEM_CODES[item_number - 1]


def calculate_bcc(data: bytes) -> int:
    """XOR of all bytes - used when BCC code handling is enabled on the printer."""
    result = 0
    for b in data:
        result ^= b
    return result


# 
# Custom exceptions
class PrinterError(Exception):
    """Base exception for all printer errors."""

class PrinterOfflineError(PrinterError):
    """Printer is offline or not ready."""

class PrinterTimeoutError(PrinterError):
    """No response received within timeout period."""

class PrinterNAKError(PrinterError):
    """Printer returned NAK indicating invalid data or busy state."""


# 
# Transport layer - Serial
# 
class _SerialTransport:
    """RS-232C communication via USB-to-serial converter."""

    def __init__(
        self,
        port: str,
        baud_rate: int,
        data_bits: int,
        parity: str,
        stop_bits: int,
        timeout: float,
    ):
        import serial as _serial

        parity_map = {
            "none": _serial.PARITY_NONE,
            "even": _serial.PARITY_EVEN,
            "odd":  _serial.PARITY_ODD,
        }
        stop_map = {
            1: _serial.STOPBITS_ONE,
            2: _serial.STOPBITS_TWO,
        }
        self._ser = _serial.Serial(
            port=port,
            baudrate=baud_rate,
            bytesize=data_bits,
            parity=parity_map[parity.lower()],
            stopbits=stop_map[stop_bits],
            timeout=timeout,
        )

    def send(self, data: bytes) -> None:
        self._ser.write(data)

    def recv(self, length: int = 1, timeout: float = 2.0) -> bytes:
        self._ser.timeout = timeout
        return self._ser.read(length)

    def close(self) -> None:
        if self._ser.is_open:
            self._ser.close()


# Transport layer - Ethernet (Tunnel)
class _EthernetTransport:
    """
    TCP/IP Tunnel communication.
    Uses the same serial protocol over LAN - recommended for UX2.
    Default printer IP: 192.168.0.1, default port: 1024.
    """

    def __init__(self, host: str, port: int, timeout: float):
        self._host    = host
        self._port    = port
        self._timeout = timeout
        self._sock: Optional[socket.socket] = None

    def connect(self) -> None:
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.settimeout(self._timeout)
        self._sock.connect((self._host, self._port))

    def send(self, data: bytes) -> None:
        if self._sock is None:
            raise RuntimeError("Not connected - call connect() first")
        self._sock.sendall(data)

    def recv(self, length: int = 1, timeout: float = 2.0) -> bytes:
        if self._sock is None:
            raise RuntimeError("Not connected")
        self._sock.settimeout(timeout)
        try:
            return self._sock.recv(length)
        except socket.timeout:
            return b""

    def close(self) -> None:
        if self._sock:
            try:
                self._sock.close()
            except Exception:
                pass
            self._sock = None


# Main SDK class
class HitachiUX2:
    """
    Python SDK for the Hitachi UX2-D160W Industrial Inkjet Printer.

    Supports Ethernet (Tunnel) and Serial (RS-232C) communication modes.
    All commands match the official Hitachi UX2 Communication User's Manual.

    Parameters
    ----------
    mode : str
        "ethernet" - Tunnel communication over LAN (recommended).
        "serial"   - RS-232C via USB-to-serial adapter.

    Ethernet parameters:
        host (str)      Printer IP. Default: "192.168.0.1"
        port (int)      TCP port.   Default: 1024
        timeout (float) Socket timeout seconds. Default: 5.0

    Serial parameters:
        serial_port (str)   e.g. "COM3" or "/dev/ttyUSB0"
        baud_rate (int)     Default: 4800 (printer default)
        data_bits (int)     7 or 8. Default: 8
        parity (str)        "none"/"even"/"odd". Default: "none"
        stop_bits (int)     1 or 2. Default: 1
        serial_timeout (float) Read timeout. Default: 2.0

    Common parameters:
        use_enq (bool)  Send ENQ handshake before transmitting. Default: True
        use_bcc (bool)  Append BCC checksum byte. Default: False
                        Must match "BCC code handling" setting on the printer.
        log_level       Python logging level. Default: logging.INFO
    """

    def __init__(
        self,
        mode: str = "ethernet",
        # Ethernet
        host: str = "192.168.0.1",
        port: int = 1024,
        timeout: float = 5.0,
        # Serial
        serial_port: str = "COM3",
        baud_rate: int = 4800,
        data_bits: int = 8,
        parity: str = "none",
        stop_bits: int = 1,
        serial_timeout: float = 2.0,
        # Common
        use_enq: bool = True,
        use_bcc: bool = False,
        log_level: int = logging.INFO,
    ):
        self.mode    = mode.lower()
        self.use_enq = use_enq
        self.use_bcc = use_bcc

        logging.basicConfig(
            level=log_level,
            format="[%(asctime)s] %(levelname)-8s %(name)s: %(message)s",
            datefmt="%H:%M:%S",
        )
        self._log = logging.getLogger("HitachiUX2")

        if self.mode == "ethernet":
            self._transport = _EthernetTransport(host, port, timeout)
            self._log.info("Mode: Ethernet (Tunnel) -> %s:%d", host, port)
        elif self.mode == "serial":
            self._transport = _SerialTransport(
                serial_port, baud_rate, data_bits, parity, stop_bits, serial_timeout
            )
            self._log.info("Mode: Serial -> %s @ %d baud", serial_port, baud_rate)
        else:
            raise ValueError(f"mode must be 'ethernet' or 'serial', got: {mode!r}")

    # Connection management

    def connect(self) -> None:
        """Open connection to the printer."""
        if self.mode == "ethernet":
            self._transport.connect()
        self._log.info("Connected to printer")

    def disconnect(self) -> None:
        """Close connection cleanly."""
        self._transport.close()
        self._log.info("Disconnected")

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *_):
        self.disconnect()

    # Low-level protocol

    def _send_raw(self, data: bytes) -> None:
        self._log.debug("TX -> %s", data.hex(" ").upper())
        self._transport.send(data)

    def _recv_byte(self, timeout: float = 3.0) -> Optional[int]:
        raw = self._transport.recv(1, timeout)
        if raw:
            self._log.debug("RX <- %02X", raw[0])
            return raw[0]
        return None

    def _enq_ack(self) -> None:
        """
        Send ENQ and wait for ACK.
        Raises PrinterOfflineError if NAK received.
        Raises PrinterTimeoutError if no response.
        """
        self._send_raw(bytes([ENQ]))
        resp = self._recv_byte(timeout=3.0)
        if resp is None:
            raise PrinterTimeoutError(
                "No response to ENQ. Check cable/network and printer power."
            )
        if resp == NAK:
            raise PrinterOfflineError(
                "Printer returned NAK to ENQ. "
                "It may be offline, busy, or in fault state."
            )
        if resp != ACK:
            raise PrinterError(f"Unexpected response to ENQ: 0x{resp:02X}")

    def _wait_ack(self, context: str = "", timeout: float = 5.0) -> None:
        """Wait for final ACK after STX...ETX frame."""
        resp = self._recv_byte(timeout=timeout)
        if resp is None:
            raise PrinterTimeoutError(
                f"Timed out waiting for ACK"
                + (f" ({context})" if context else "")
            )
        if resp == NAK:
            raise PrinterNAKError(
                f"Printer returned NAK - data may be invalid or printer busy"
                + (f" ({context})" if context else "")
            )
        if resp != ACK:
            raise PrinterError(
                f"Unexpected byte 0x{resp:02X} when expecting ACK"
                + (f" ({context})" if context else "")
            )

    def _transmit(self, payload: bytes, context: str = "") -> None:
        """
        Full transmission handshake:
          [ENQ -> ACK]  STX payload ETX [BCC]  -> ACK

        payload : bytes
            The data bytes to place between STX and ETX.
        context : str
            Label for logging/error messages.
        """
        frame_size = len(payload) + 2  # +2 for STX and ETX
        if frame_size > 3000:
            raise ValueError(
                f"Payload too large: {frame_size} bytes (max 3000 incl. STX/ETX)"
            )

        frame = bytes([STX]) + payload + bytes([ETX])
        if self.use_bcc:
            frame += bytes([calculate_bcc(frame)])

        # Handshake
        if self.use_enq:
            self._enq_ack()

        self._send_raw(frame)
        self._wait_ack(context)
        self._log.debug("Transmission successful: %s", context or "ok")

    # Online / Offline control  

    def go_online(self) -> None:
        """Switch printer to online mode (ready to print)."""
        payload = bytes([ESC2, HDR_ONLINE, ONLINE_CMD])
        self._transmit(payload, "go_online")
        self._log.info("Printer: ONLINE")

    def go_offline(self) -> None:
        """Switch printer to offline mode."""
        payload = bytes([ESC2, HDR_ONLINE, OFFLINE_CMD])
        self._transmit(payload, "go_offline")
        self._log.info("Printer: OFFLINE")

    # Remote operation  

    def _remote_op(self, cmd_byte: int, name: str) -> None:
        payload = bytes([ESC2, HDR_REMOTE_OP, cmd_byte])
        self._transmit(payload, f"remote_op:{name}")
        self._log.info("Remote operation: %s", name)

    def ink_start(self) -> None:
        """Start ink ejection."""
        self._remote_op(REMOTE_INK_START, "ink_start")

    def ink_stop(self) -> None:
        """Stop ink ejection (safe shutdown of ink system)."""
        self._remote_op(REMOTE_INK_STOP, "ink_stop")

    def deflection_on(self) -> None:
        """Turn deflection voltage ON."""
        self._remote_op(REMOTE_DEFLECT_ON, "deflection_on")

    def deflection_off(self) -> None:
        """Turn deflection voltage OFF."""
        self._remote_op(REMOTE_DEFLECT_OFF, "deflection_off")

    def reset_error(self) -> None:
        """Reset the current printer error/fault."""
        self._remote_op(REMOTE_ERROR_RESET, "error_reset")

    # Print content transmission 

    def send_print_content(self, items: Dict[int, str]) -> None:
        """
        Send text to one or more print items.

        Parameters
        ----------
        items : dict
            {item_number: text_string}
            Example: {1: "LOT A123", 2: "2024-05-12"}

        Notes
        -----
        - Items not included in the dict are unchanged on the printer.
        - Text must be ASCII printable characters (0x20-0x7E).
        - Total payload must not exceed 3000 bytes.
        - To erase an item's text, send an empty string: {1: ""}
        """
        if not items:
            raise ValueError("items dict must not be empty")

        payload = bytearray()
        for item_num in sorted(items.keys()):
            text = items[item_num]
            code = item_code(item_num)
            payload += bytes([DLE, code])
            if text:
                payload += text.encode("ascii")

        self._transmit(bytes(payload), f"print_content{list(items.keys())}")
        self._log.info("Sent print content: %s", items)

    def send_print_content_with_item_count(
        self, total_items: int, items: Dict[int, str]
    ) -> None:
        """
        Send print content in "number-of-items specifying" mode.
        Print items beyond total_items will be deleted.

        Parameters
        ----------
        total_items : int
            Total number of print items in the job after this call.
        items : dict
            {item_number: text_string} for items to update.

        Notes
        -----
        Must NOT be sent together with print format or print specifications.
        """
        payload = bytearray([ESC2, HDR_ITEM_COUNT])
        for item_num in sorted(items.keys()):
            code = item_code(item_num)
            payload += bytes([DLE, code])
            payload += items[item_num].encode("ascii")

        self._transmit(bytes(payload), f"print_content_item_count(total={total_items})")
        self._log.info(
            "Sent print content with item count (%d total): %s", total_items, items
        )

    # Print data recall 

    def recall_print_data(self, job_number: int) -> None:
        """
        Load a saved print data job by number.

        Parameters
        ----------
        job_number : int
            Job number to load, range 1-2000.

        Notes
        -----
        This must be transmitted independently - not combined with
        print content or other data in the same session.
        """
        if not 1 <= job_number <= 2000:
            raise ValueError(f"job_number must be 1-2000, got {job_number}")

        # ESC2 20H 31H [4-digit ASCII job number]
        job_str = f"{job_number:04d}".encode("ascii")
        payload = bytes([ESC2, HDR_PRINT_RECALL, 0x31]) + job_str
        self._transmit(payload, f"recall_job#{job_number}")
        self._log.info("Recalled print data job #%04d", job_number)

    # Print data registration 
  

    def register_print_data(
        self, job_number: int, job_name: Optional[str] = None
    ) -> None:
        """
        Save the currently displayed print data as a job.

        Parameters
        ----------
        job_number : int
            Registration number 1-2000.
        job_name : str, optional
            Job name, max 12 ASCII characters.
            If omitted, printer auto-generates a name from the current
            job name with the last 4 digits replaced by job_number.
        """
        if not 1 <= job_number <= 2000:
            raise ValueError(f"job_number must be 1-2000, got {job_number}")
        if job_name and len(job_name) > 12:
            raise ValueError(f"job_name max 12 chars, got {len(job_name)}")

        job_str = f"{job_number:04d}".encode("ascii")
        payload = bytearray([ESC2, HDR_PRINT_REGISTER, 0x31]) + job_str

        if job_name is not None:
            payload += bytes([ESC2, HDR_PRINT_REGISTER, 0x32])
            payload += job_name.encode("ascii")

        self._transmit(bytes(payload), f"register_job#{job_number}")
        self._log.info(
            "Registered job #%04d (name=%r)", job_number, job_name or "(auto)"
        )

    # ──────────────────────────────────────────────────────────────
    # Time control  (Section 1.3.6)
    # ──────────────────────────────────────────────────────────────

    def set_time(self, dt: Optional[datetime] = None) -> None:
        """
        Set the printer's internal clock.

        Parameters
        ----------
        dt : datetime, optional
            Date/time to set. Defaults to current local time.
        """
        if dt is None:
            dt = datetime.now()

        # Format: ESC2 HDR_TIME_CTRL 31H YY MM DD HH MM SS (all 2-digit ASCII)
        time_str = dt.strftime("%y%m%d%H%M%S").encode("ascii")
        payload = bytes([ESC2, HDR_TIME_CTRL, 0x31]) + time_str
        self._transmit(payload, "set_time")
        self._log.info("Set printer clock: %s", dt.strftime("%Y-%m-%d %H:%M:%S"))

    def sync_time(self) -> None:
        """Sync printer clock to current system time."""
        self.set_time(datetime.now())

    # ──────────────────────────────────────────────────────────────
    # Print item deletion  (Section 1.3.12)
    # ──────────────────────────────────────────────────────────────

    def delete_print_items(self) -> None:
        """
        Delete all print items from the current job except the first.
        The first print item is always retained (per protocol spec).

        Must be transmitted independently.
        """
        payload = bytes([ESC2, HDR_ITEM_DELETE, 0x31])
        self._transmit(payload, "delete_print_items")
        self._log.info("Deleted print items (first item kept)")

    # ──────────────────────────────────────────────────────────────
    # Count reset  (Section 1.3.11-4)
    # ──────────────────────────────────────────────────────────────

    def reset_count(self) -> None:
        """
        Reset all count blocks to their preset reset values.
        Must be transmitted independently.
        """
        payload = bytes([ESC2, HDR_COUNT_RESET, 0x35])
        self._transmit(payload, "reset_count")
        self._log.info("Count reset")

    # ──────────────────────────────────────────────────────────────
    # High-level convenience methods
    # ──────────────────────────────────────────────────────────────

    def print_text(self, text: str, item: int = 1) -> None:
        """
        Shortcut: send a single text string to one print item.

        Parameters
        ----------
        text : str
            ASCII text to print.
        item : int
            Print item number (default: 1).
        """
        self.send_print_content({item: text})

    def ping(self) -> bool:
        """
        Test communication by sending ENQ and checking for ACK.

        Returns
        -------
        bool
            True if printer responded with ACK.
        """
        try:
            self._send_raw(bytes([ENQ]))
            resp = self._recv_byte(timeout=3.0)
            ok = (resp == ACK)
            self._log.info("Ping: %s", "OK" if ok else f"FAILED (got 0x{resp:02X})" if resp else "TIMEOUT")
            return ok
        except Exception as e:
            self._log.warning("Ping error: %s", e)
            return False

    def startup_sequence(self, delay: float = 2.0) -> None:
        """
        Full startup: go online -> ink start -> deflection on.

        Parameters
        ----------
        delay : float
            Seconds to wait between each step. Default: 2.0
        """
        self._log.info("=== Startup sequence ===")
        self.go_online()
        time.sleep(delay)
        self.ink_start()
        time.sleep(delay)
        self.deflection_on()
        self._log.info("=== Printer ready ===")

    def shutdown_sequence(self, delay: float = 1.0) -> None:
        """
        Safe shutdown: deflection off -> ink stop -> go offline.

        Parameters
        ----------
        delay : float
            Seconds to wait between each step. Default: 1.0
        """
        self._log.info("=== Shutdown sequence ===")
        self.deflection_off()
        time.sleep(delay)
        self.ink_stop()
        time.sleep(delay)
        self.go_offline()
        self._log.info("=== Printer offline ===")


# ─────────────────────────────────────────────────────────────────
# Quick test / demo  (python hitachi_ux2_sdk.py)
# ─────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys

    print("=" * 60)
    print("  Hitachi UX2-D160W SDK - Quick Connection Test")
    print("=" * 60)

    MODE         = "ethernet"        # "ethernet" or "serial"
    PRINTER_IP   = "192.168.0.250"    # default printer IP
    PRINTER_PORT = 1024              # default Tunnel comm port
    SERIAL_PORT  = "COM3"           # only used in serial mode
    BAUD_RATE    = 4800             # change if different on printer
    

    if MODE == "ethernet":
        printer = HitachiUX2(
            mode="ethernet",
            host=PRINTER_IP,
            port=PRINTER_PORT,
        )
    else:
        printer = HitachiUX2(
            mode="serial",
            serial_port=SERIAL_PORT,
            baud_rate=BAUD_RATE,
        )

    try:
        printer.connect()

        # Test communication
        if not printer.ping():
            print("WARNING: No response from printer. Check IP/cable and settings.")
            sys.exit(1)
        print("Ping OK")

        # Sync clock
        printer.sync_time()
        print("Clock synced")

        # Go online
        printer.go_online()
        print("Printer online")

        # Send print content
        printer.send_print_content({
            1: "LOT A123",
            2: datetime.now().strftime("%Y-%m-%d"),
        })
        print("Print content sent")

        print("\nAll commands completed successfully!")

    except PrinterOfflineError as e:
        print(f"\nPRINTER OFFLINE: {e}")
        sys.exit(1)
    except PrinterNAKError as e:
        print(f"\nPRINTER ERROR (NAK): {e}")
        sys.exit(1)
    except PrinterTimeoutError as e:
        print(f"\nTIMEOUT: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"\nUNEXPECTED ERROR: {type(e).__name__}: {e}")
        sys.exit(1)
    finally:
        printer.disconnect()
