#!/usr/bin/env python3
"""Montre _site/ sur ce Mac, avec les mêmes adresses que GitHub Pages.

    python3 generateur/serveur.py [port] [--maison]

--maison ouvre aussi le site aux téléphones du réseau de la maison.
"""
import http.server, pathlib, socket, sys

SITE = pathlib.Path(__file__).resolve().parent.parent / "_site"


class Pages(http.server.SimpleHTTPRequestHandler):
    def send_head(self):
        chemin = self.path.split("?")[0]
        if chemin in ("/", "/cuisine", "/cuisine/recettes"):
            self.send_response(301)
            self.send_header("Location", {"/cuisine/recettes": "/cuisine/recettes/"}.get(chemin, "/cuisine/"))
            self.end_headers()
            return None
        self.trouve = self.fichier(chemin)
        if self.trouve:
            return super().send_head()
        corps = (SITE / "404.html").read_bytes()
        self.send_response(404)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        if self.command == "GET":
            self.wfile.write(corps)
        return None

    def fichier(self, chemin):
        nom = chemin.removeprefix("/cuisine/")
        for f in (SITE / nom, SITE / (nom + ".html"), SITE / nom / "index.html"):
            if nom != chemin and f.is_file() and f.resolve().is_relative_to(SITE):
                return str(f)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")  # toujours la dernière version construite
        super().end_headers()

    def translate_path(self, _):
        return self.trouve

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    port = next((int(a) for a in sys.argv[1:] if a.isdigit()), 8080)
    maison = "--maison" in sys.argv
    print(f"http://{socket.gethostname() if maison else 'localhost'}:{port}/cuisine/", flush=True)
    http.server.ThreadingHTTPServer(("0.0.0.0" if maison else "127.0.0.1", port), Pages).serve_forever()
