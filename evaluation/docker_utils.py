import json
import secrets
import shlex
import subprocess
import time

import requests

#: One shared secret per published port: the helper checks it, the harness sends
#: it. Kept in memory because both sides live in this process's lifetime.
_HELPER_TOKENS: dict = {}


def run_docker_command(command):
    full_command = f"{command}"
    result = subprocess.run(full_command, shell=True, capture_output=True, text=True)
    return result.returncode, result.stdout, result.stderr


def create_docker_container(docker_image_name, docker_port, docker_local_port):
    # Publish to 127.0.0.1 only. `-p 6060:6060` listens on every interface of
    # the host, and the helper inside (reported in issue #15) accepts an adb
    # command string without authentication -- on a shared machine that is a
    # shell on the host through the privileged container. The harness talks to
    # localhost anyway, so the LAN has no reason to reach it.
    token = secrets.token_hex(16)
    command = (
        f"docker run -itd --privileged "
        f"-p 127.0.0.1:{docker_local_port}:{docker_port} "
        f"-e ADB_HELPER_TOKEN={token} {docker_image_name}"
    )
    returncode, stdout, stderr = run_docker_command(command)
    time.sleep(10)
    if returncode == 0:
        container_id = stdout.strip()
        _HELPER_TOKENS[docker_local_port] = token
        # TODO: add to final docker
        command = f"docker cp adb_client.py {container_id}:/"
        returncode, stdout, stderr = run_docker_command(command)
        return container_id
    else:
        print(returncode, stdout, stderr)
        raise Exception(f"Error creating container: {stderr}")


def execute_command_in_container(container_id, command):
    full_command = f"docker exec -d {container_id} /bin/bash -c \"{command}\""
    returncode, stdout, stderr = run_docker_command(full_command)
    if returncode == 0:
        return stdout
    else:
        print(returncode, stdout, stderr)
        raise Exception(f"Error executing command: {stderr}")


def remove_docker_container(container_id):
    stop_command = f"docker stop {container_id}"
    remove_command = f"docker rm {container_id}"

    run_docker_command(stop_command)
    returncode, stdout, stderr = run_docker_command(remove_command)
    if returncode == 0:
        return f"Container {container_id} has been removed."
    else:
        raise Exception(f"Error removing container: {stderr}")


def cp_docker(local_path, docker_path, container_id, local_to_docker=True):
    if local_to_docker:
        command = f"docker cp {local_path} {container_id}:{docker_path}"
        returncode, stdout, stderr = run_docker_command(command)
        if returncode == 0:
            return stdout
        else:
            print(returncode, stdout, stderr)
            raise Exception(f"Error copying file: {stderr}")
    else:
        command = f"docker cp {container_id}:{docker_path} {local_path}"
        returncode, stdout, stderr = run_docker_command(command)
        if returncode == 0:
            return stdout
        else:
            print(returncode, stdout, stderr)
            raise Exception(f"Error copying file: {stderr}")


def send_post_request(url, headers, data, max_attempts=10, retry_interval=3, timeout=120):
    attempts = 0
    while attempts < max_attempts:
        try:
            response = requests.post(url, headers=headers, data=json.dumps(data), timeout=timeout)
            return response.json()
        except Exception as e:
            print(f"Error occurred: {e}")
            attempts += 1
            if attempts < max_attempts:
                print(f"Timeout occurred. Retrying... Attempt {attempts}/{max_attempts}")
                print(data)
                time.sleep(retry_interval)
            else:
                return {'error': f'Timeout occurred after {max_attempts} attempts'}


def _headers(port):
    headers = {'Content-Type': 'application/json'}
    token = _HELPER_TOKENS.get(port, "")
    if token:
        headers['X-ADB-Token'] = token
    return headers


def start_avd(port, avd_name):
    print(f"Starting AVD: {avd_name}")
    url = f'http://localhost:{port}/start'
    headers = _headers(port)
    data = {'avd_name': avd_name}
    return send_post_request(url, headers, data)


_UNSAFE_GREP_CHARS = set("^$*+?[](){}\\;&`<>!\n\r")


def _split_grep_pipe(command):
    if not isinstance(command, str) or "|" not in command:
        return command, None
    parts = command.split("|")
    if len(parts) != 2:
        return command, None
    base_cmd, rhs = parts[0].strip(), parts[1].strip()
    if not base_cmd or not rhs:
        return command, None
    try:
        tokens = shlex.split(rhs)
    except ValueError:
        return command, None
    if (
        len(tokens) != 2
        or tokens[0] != "grep"
        or not tokens[1]
        or tokens[1].startswith("-")
        or any(ch in _UNSAFE_GREP_CHARS for ch in tokens[1])
    ):
        return command, None
    return base_cmd, tokens[1]


def execute_adb_command(port, command):
    # print(f"Executing ADB command: {command}")
    url = f'http://localhost:{port}/execute'
    headers = _headers(port)
    base_command, grep_pattern = _split_grep_pipe(command)
    data = {'command': base_command}
    response = send_post_request(url, headers, data)
    if (
        grep_pattern is not None
        and isinstance(response, dict)
        and isinstance(response.get("result"), str)
        and response["result"] != "ERROR"
    ):
        matched = [line for line in response["result"].splitlines() if grep_pattern in line]
        return {**response, "result": "\n".join(matched)}
    return response


def stop_avd(port, avd_name):
    url = f'http://localhost:{port}/stop'
    headers = _headers(port)
    data = {'avd_name': avd_name}
    return send_post_request(url, headers, data)
