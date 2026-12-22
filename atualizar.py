"""Busca a programação no meuguia.TV (uso autorizado) e grava dados.json."""
import json, re, sys, time, urllib.request
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser

BASE = "https://meuguia.tv"
BR = timezone(timedelta(hours=-3))  # horário de Brasília
CATEGORIAS = {"Filmes": "Filmes", "Series": "Séries", "Esportes": "Esportes",
              "Infantil": "Infantil", "Variedades": "Variedades",
              "Documentarios": "Documentários", "Noticias": "Notícias", "Aberta": "TV aberta"}

def baixar(caminho):
    pedido = urllib.request.Request(BASE + caminho, headers={"User-Agent": "Mozilla/5.0 (ProgramacaoDeCanais DigitalMix)"})
    for tentativa in (1, 2):
        try:
            with urllib.request.urlopen(pedido, timeout=30) as r:
                time.sleep(0.5)  # não sobrecarregar o site
                return r.read().decode("utf-8", "replace")
        except Exception as e:
            erro = e
            time.sleep(3)
    print("Falhou:", caminho, erro)
    return ""

class Canal(HTMLParser):
    """Lê o nome (h1), os dias, os horários, os títulos (h2) e os gêneros (h3)."""
    def __init__(self, agora):
        super().__init__()
        self.agora, self.tag, self.nome = agora, "", ""
        self.dia = self.hora = None
        self.programas = []
    def handle_starttag(self, tag, attrs):
        if tag in ("h1", "h2", "h3", "script", "style"):
            self.tag = tag
    def handle_endtag(self, tag):
        if tag == self.tag:
            self.tag = ""
    def handle_data(self, texto):
        texto = texto.strip()
        if not texto or self.tag in ("script", "style"):
            return
        data = re.fullmatch(r"(?:segunda|terça|quarta|quinta|sexta|sábado|domingo)[^,]*,\s*(\d{1,2})/(\d{1,2})", texto, re.I)
        if data:
            d, m = map(int, data.groups())
            anos = [self.agora.year - 1, self.agora.year, self.agora.year + 1]
            self.dia = min((datetime(a, m, d, tzinfo=BR) for a in anos if not (m == 2 and d == 29 and a % 4)),
                           key=lambda x: abs(x - self.agora))
        elif re.fullmatch(r"\d{1,2}:\d{2}", texto):
            self.hora = tuple(map(int, texto.split(":")))
        elif self.tag == "h1":
            self.nome = texto
        elif self.tag == "h2" and self.dia and self.hora:
            inicio = self.dia.replace(hour=self.hora[0], minute=self.hora[1])
            self.programas.append([int(inicio.timestamp()), texto, ""])
            self.hora = None
        elif self.tag == "h3" and self.programas:
            self.programas[-1][2] = texto

def main():
    agora = datetime.now(BR)
    try:
        with open("dados.json", encoding="utf-8") as f:
            antigos = {c["id"]: c for c in json.load(f)["canais"]}
    except (OSError, ValueError, KeyError):
        antigos = {}

    codigos = {}
    for slug, nome in CATEGORIAS.items():
        for cod in re.findall(r'/programacao/canal/([^"\'?#<> ]+)', baixar("/programacao/categoria/" + slug)):
            codigos.setdefault(cod, set()).add(nome)

    canais, novos = [], 0
    inicio, fim = (agora - timedelta(hours=8)).timestamp(), (agora + timedelta(hours=48)).timestamp()
    for cod, cats in codigos.items():
        p = Canal(agora)
        p.feed(baixar("/programacao/canal/" + cod))
        programas = [x for x in p.programas if inicio <= x[0] <= fim]
        if programas:
            novos += len(programas)
            canais.append({"id": cod, "nome": p.nome or cod, "cats": sorted(cats), "prog": programas})
        elif cod in antigos:  # este canal falhou: mantém o que já havia
            canais.append(antigos[cod])

    if not novos:
        print("Nenhum programa encontrado. A versão anterior foi mantida.")
        sys.exit(0 if antigos else 1)
    # canais de categorias que não carregaram
    vistos = {c["id"] for c in canais}
    canais += [c for i, c in antigos.items() if i not in vistos and c["prog"][-1][0] > agora.timestamp()]
    canais.sort(key=lambda c: c["nome"].lower())
    with open("dados.json", "w", encoding="utf-8") as f:
        json.dump({"atualizado": int(agora.timestamp()), "canais": canais}, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(canais)} canais, {novos} programas.")

if __name__ == "__main__":
    main()
