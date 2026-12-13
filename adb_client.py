import os
import re
import shlex
import shutil
import subprocess
import time
from flask import Flask, request, jsonify

#: Everything the helper needs to reach adb, and nothing else. A command is
#: split into argv and run without a shell: the old version checked
#: ``startswith("adb")`` and then handed the rest of the string to
#: ``shell=True``, so ``adb shell; rm -rf /`` passed the check and the part
#: after the semicolon ran (reported as an unauthenticated RCE in #15).
ADB_BIN = "/root/.android/platform-tools/adb"
_SHELL_META = set(";|&$`<>\n\r(){}[]*?~!#")

#: Optional shared secret. When set (the harness passes a random one into the
#: container), every route requires it in ``X-ADB-Token``. Externally the port
#: is published to 127.0.0.1 only -- see evaluation/docker_utils.py.
HELPER_TOKEN_ENV = "ADB_HELPER_TOKEN"


class UnsafeCommand(ValueError):
    """A command that would need a shell, or a name that would need quoting."""


def validate_avd_name(avd_name) -> str:
    """An AVD name goes into the emulator's argv; a leading '-' is an option."""
    name = str(avd_name or "").strip()
    if not name:
        raise UnsafeCommand("empty AVD name")
    if name.startswith("-"):
        raise UnsafeCommand("AVD name may not start with '-'")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,63}", name):
        raise UnsafeCommand("AVD name has characters the emulator would misread")
    return name


def split_adb_command(adb_command: str) -> list:
    """Turn "adb -s X shell getprop y" into an argv list, or refuse it.

    No shell means no quoting rules, so anything that only made sense to a shell
    (``;``, pipes, substitution, redirection, globs) is refused outright rather
    than silently passed to adb as a weird argument.
    """
    text = str(adb_command or "").strip()
    if not text.startswith("adb"):
        raise UnsafeCommand("command must start with 'adb'")
    if any(ch in _SHELL_META for ch in text):
        raise UnsafeCommand("shell metacharacters are not allowed in an adb command")
    parts = shlex.split(text)
    if not parts or parts[0] != "adb":
        raise UnsafeCommand("command must start with the adb binary")
    return [ADB_BIN, *parts[1:]]


def list_all_devices():
    adb_command = "adb devices"
    device_list = []
    result = EmulatorController.execute_adb(adb_command)
    if result != "ERROR":
        devices = result.split("\n")[1:]
        for d in devices:
            device_list.append(d.split()[0])

    return device_list


def get_adb_device_name(avd_name=None):
    device_list = list_all_devices()
    for device in device_list:
        command = f"adb -s {device} emu avd name"
        ret = EmulatorController.execute_adb(command)
        ret = ret.split("\n")[0]
        if ret == avd_name:
            return device
    return None


app = Flask(__name__)


@app.before_request
def _require_helper_token():
    """Refuse callers that do not present the shared secret, when one is set."""
    expected = os.environ.get(HELPER_TOKEN_ENV, "")
    if not expected:
        return None
    if request.headers.get("X-ADB-Token", "") != expected:
        return jsonify({"error": "unauthorised"}), 401
    return None


class Config:
    avd_log_dir = "/logs"  # 请根据实际路径进行修改


class EmulatorController:
    def __init__(self):
        self.avd_log_dir = "logs"
        self.emulator_process = None
        self.out_file = None

    @classmethod
    def execute_adb(self, adb_command):
        print(f"Executing command: {adb_command}")
        argv = split_adb_command(adb_command)      # raises UnsafeCommand
        try:
            result = subprocess.run(argv, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, text=True)
        except FileNotFoundError:
            # Same contract as before for a missing binary: "ERROR", not a 500.
            print(f"adb is not at {ADB_BIN}")
            return "ERROR"
        print(f"Return code: {result}")
        if result.returncode == 0:
            return result.stdout.strip()
        print(f"Command execution failed: {adb_command}")
        print(result.stderr)
        return "ERROR"

    def start_emulator(self, avd_name):
        avd_name = validate_avd_name(avd_name)
        print(f"Starting Android Emulator with AVD name: {avd_name}")

        if not os.path.exists(self.avd_log_dir):
            os.makedirs(self.avd_log_dir, exist_ok=True)

        self.out_file = open(os.path.join(self.avd_log_dir, 'emulator_output.txt'), 'a')
        self.emulator_process = subprocess.Popen(
            ["/root/.android/emulator/emulator", "-avd", avd_name, "-no-snapshot-save", "-no-window", "-no-audio"],
            stdout=self.out_file,
            stderr=self.out_file
        )

        print("Waiting for the emulator to start...")

        while True:
            time.sleep(1)
            try:
                device = get_adb_device_name(avd_name)
            except:
                import traceback
                traceback.print_exc()
                continue
            if device is not None:
                break

        print("Device name: ", device)
        print("AVD name: ", avd_name)

        while True:
            boot_complete = f"adb -s {device} shell getprop init.svc.bootanim"
            boot_complete = self.execute_adb(boot_complete)
            if boot_complete == 'stopped':
                print("Emulator started successfully")
                break
            time.sleep(1)

        time.sleep(1)

        device_list = list_all_devices()
        if len(device_list) == 1:
            device = device_list[0]
            print(f"Device selected: {device}")

        return device

    def stop_emulator(self, avd_name):
        print("Stopping Android Emulator...")
        if self.emulator_process:
            self.emulator_process.terminate()

        while True:
            try:
                device = get_adb_device_name(avd_name)
                command = f"adb -s {device} reboot -p"
                ret = self.execute_adb(command)
                self.emulator_process.terminate()
            except:
                device = None
            if device is None:
                print("Emulator stopped successfully")
                break


        if self.out_file:
            self.out_file.close()


emulator_controller = EmulatorController()


@app.route('/start', methods=['POST'])
def start():
    avd_name = request.json.get('avd_name')
    if not avd_name:
        return jsonify({"error": "No AVD name provided"}), 400

    try:
        device = emulator_controller.start_emulator(avd_name)
    except UnsafeCommand as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"result": "Emulator started", "device": device})


@app.route('/stop', methods=['POST'])
def stop():
    avd_name = request.json.get('avd_name')
    if not avd_name:
        return jsonify({"error": "No AVD name provided"}), 400

    emulator_controller.stop_emulator(avd_name)
    return jsonify({"result": "Emulator stopped"})


@app.route('/execute', methods=['POST'])
def execute():
    adb_command = request.json.get('command')

    if not adb_command:
        return jsonify({"error": "No command provided"}), 400

    try:
        result = emulator_controller.execute_adb(adb_command)
    except UnsafeCommand as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"result": result})


if __name__ == '__main__':
    # 0.0.0.0 inside the container is what makes `docker run -p` work at all;
    # the exposure is controlled on the host side, where the port is published
    # to 127.0.0.1 only (evaluation/docker_utils.py).
    app.run(host='0.0.0.0', port=6060)
