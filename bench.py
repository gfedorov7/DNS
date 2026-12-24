import csv
import platform
import statistics
import subprocess
from contextlib import contextmanager, ExitStack
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from socketserver import BaseRequestHandler, UDPServer
from threading import Thread
from time import perf_counter, sleep

import dns.message
import dns.query
import dns.rrset

A, B = "127.0.0.2", "127.0.0.3"


class Health(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.server.silent:
            sleep(.25)
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"OK")

    def log_message(self, *args):
        pass


class DNS(BaseRequestHandler):
    def handle(self):
        data, sock = self.request
        query = dns.message.from_wire(data)
        reply = dns.message.make_response(query)
        reply.answer.append(dns.rrset.from_text(
            "game.test.", 60, "IN", "A", *self.server.addresses))
        sock.sendto(reply.to_wire(want_shuffle=False), self.client_address)


@contextmanager
def serve(server):
    with server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()


@contextmanager
def drop_syn(port):
    rule = ["INPUT", "-i", "lo", "-d", A, "-p", "tcp",
            "--dport", str(port), "--syn", "-j", "DROP"]
    subprocess.run(["iptables", "-I", *rule], check=True)
    try:
        yield
        subprocess.run(["iptables", "-nvxL", "INPUT"], check=True)
    finally:
        subprocess.run(["iptables", "-D", *rule], check=True)


def attempt(ip, port):
    client = HTTPConnection(ip, port, timeout=.15)
    stage = "connect"
    try:
        client.connect()
        stage = "http"
        client.request("GET", "/health")
        response = client.getresponse()
        return "ok" if response.status == 200 and response.read() == b"OK" else "invalid"
    except OSError as error:
        return stage + "_" + type(error).__name__
    finally:
        client.close()


def measure(endpoint, port, strategy):
    query = dns.message.make_query("game.test.", "A")
    start = perf_counter()
    reply = dns.query.udp(query, endpoint[0], port=endpoint[1], timeout=1)
    ips = [item.address for item in reply.answer[0]]
    results = []
    for ip in (ips if strategy == "S2" else ips[:1]):
        results.append(attempt(ip, port))
        if results[-1] == "ok":
            break
    ms = (perf_counter() - start) * 1000
    return int(results[-1] == "ok"), ms, len(results), " ".join(ips), " ".join(results)


def run():
    print(platform.release(), platform.python_version(), dns.__version__)
    with serve(ThreadingHTTPServer((B, 0), Health)) as backup, serve(
        UDPServer(("127.0.0.1", 0), DNS)
    ) as resolver, open("raw.csv", "x", newline="") as output:
        backup.silent = False
        port = backup.server_port
        writer = csv.writer(output)
        writer.writerow("state strategy trial success ms attempts dns_order outcomes".split())
        for state in ("healthy", "closed", "silent", "drop"):
            with ExitStack() as stack:
                if state != "closed":
                    primary = stack.enter_context(serve(ThreadingHTTPServer((A, port), Health)))
                    primary.silent = state == "silent"
                if state == "drop":
                    stack.enter_context(drop_syn(port))
                for strategy in ("S1", "S2", "S3"):
                    resolver.addresses = [B] if strategy == "S3" and state != "healthy" else [A, B]
                    rows = []
                    for trial in range(1, 31):
                        row = measure(resolver.server_address, port, strategy)
                        writer.writerow([state, strategy, trial, *row])
                        rows.append(row)
                    success, times, counts, orders, outcomes = zip(*rows)
                    print(state, strategy, sum(success), round(statistics.median(times), 2),
                          round(sorted(times)[28], 2), statistics.mean(counts), set(outcomes))


if __name__ == "__main__":
    run()
