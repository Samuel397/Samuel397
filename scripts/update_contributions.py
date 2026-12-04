"""Atualiza os três indicadores agregados do cartão de contribuições."""

import argparse
from datetime import date, datetime
import json
from pathlib import Path
import re
import subprocess
import sys


LOGIN = "Samuel397"
CARD_PATH = "assets/github-contributions.svg"


def api(endpoint, method, payload):
    request = subprocess.run(
        ["gh", "api", "--hostname", "github.com", "--method", method, endpoint, "--input", "-"],
        input=json.dumps(payload),
        encoding="utf-8",
        capture_output=True,
        timeout=45,
        check=False,
    )
    if request.returncode:
        raise RuntimeError("Não foi possível consultar o calendário autenticado no GitHub.")
    response = json.loads(request.stdout)
    if response.get("errors"):
        raise RuntimeError("A API GraphQL retornou erros ao consultar o calendário.")
    return response


def contribution_days(today):
    identity = api("graphql", "POST", {"query": "{ viewer { login createdAt } }"})["data"]["viewer"]
    if identity["login"] != LOGIN:
        raise RuntimeError("O GitHub retornou uma conta diferente de Samuel397.")
    created = date.fromisoformat(identity["createdAt"][:10])
    fields = []
    for year in range(created.year, today.year + 1):
        start = date(year, 1, 1)
        end = min(today, date(year, 12, 31))
        fields.append(
            f'y{year}: contributionsCollection(from: "{start}T00:00:00Z", to: "{end}T23:59:59Z")'
            " { contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } } }"
        )
    data = api("graphql", "POST", {"query": "{ viewer { " + " ".join(fields) + " } }"})["data"]["viewer"]
    days = {}
    for year in range(created.year, today.year + 1):
        calendar = data[f"y{year}"]["contributionCalendar"]
        in_year = {}
        for week in calendar["weeks"]:
            for entry in week["contributionDays"]:
                day = date.fromisoformat(entry["date"])
                if day.year == year and day <= today:
                    in_year[day] = entry["contributionCount"]
        if sum(in_year.values()) != calendar["totalContributions"]:
            raise RuntimeError(f"O total do calendário do GitHub diverge da soma diária de {year}.")
        days.update(in_year)
    return created.year, days


def calculate_stats(days, today):
    longest = run = 0
    previous = date.min
    for day in sorted(day for day, count in days.items() if count > 0 and day <= today):
        run = run + 1 if (day - previous).days == 1 else 1
        longest = max(longest, run)
        previous = day
    current = run if (today - previous).days <= 1 else 0
    return sum(count for day, count in days.items() if day <= today), current, longest


def replace_once(pattern, substitute, source):
    updated, count = re.subn(pattern, substitute, source)
    if count != 1:
        raise RuntimeError("O formato do cartão ou do README mudou. Confira antes de atualizar.")
    return updated


def day_label(days):
    return "1 dia" if days == 1 else f"{days} dias"


def update_card(readme, svg, stats, first_year, now):
    total, current, longest = stats
    total_label = f"{total:,}".replace(",", ".")
    description = (
        f"{total_label} contribuições desde {first_year}, sequência atual de {day_label(current)} "
        f"e maior sequência de {day_label(longest)}."
    )
    new_svg = svg
    for x, value in ((94, total_label), (280, current), (466, longest)):
        new_svg = replace_once(
            rf'(<text x="{x}" y="89"(?: fill="#39d9ff")?>)[0-9.]+(</text>)',
            lambda match: f"{match[1]}{value}{match[2]}",
            new_svg,
        )
    new_svg = replace_once(r'(<desc id="description">)[^<]+(</desc>)',
                           lambda match: f"{match[1]}{description}{match[2]}", new_svg)
    new_readme = replace_once(r'!\[[^\]\r\n]+\]\(\./assets/github-contributions\.svg\)',
                              lambda _: f"![{description}](./{CARD_PATH})", readme)
    if (new_svg, new_readme) == (svg, readme):
        return {}
    date_label = now.strftime("%d/%m/%Y às %H:%M")
    new_readme = replace_once(
        r"_Consulta ao calendário do GitHub em [^,\r\n]+, incluindo a contagem agregada de contribuições privadas\._",
        lambda _: f"_Consulta ao calendário do GitHub em {date_label}, incluindo a contagem agregada de contribuições privadas._",
        new_readme,
    )
    return {"README.md": new_readme, CARD_PATH: new_svg}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-stats", help="Valida os valores total, sequência atual e recorde.")
    parser.add_argument("--write", action="store_true", help="Atualiza o README e a imagem no checkout.")
    options = parser.parse_args()
    now = datetime.now().astimezone()
    first_year, days = contribution_days(now.date())
    stats = calculate_stats(days, now.date())
    if options.expected_stats is not None:
        expected = tuple(int(value) for value in options.expected_stats.split(","))
        if stats != expected:
            raise RuntimeError("O calendário da credencial diverge da consulta de referência.")
        print("Calendário autenticado conferido com a referência.")

    readme = Path("README.md")
    card = Path(CARD_PATH)
    updates = update_card(
        readme.read_bytes().decode("utf-8"), card.read_bytes().decode("utf-8"), stats, first_year, now,
    )
    if updates and options.write:
        for path, content in updates.items():
            Path(path).write_bytes(content.encode("utf-8"))
        print("Cartão atualizado no checkout.")
    elif updates:
        print("Há números novos para atualizar.")
    else:
        print("Os três indicadores já estão atualizados.")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, subprocess.SubprocessError, OSError, ValueError, KeyError) as error:
        print(f"Falha ao atualizar o cartão: {error}", file=sys.stderr)
        sys.exit(1)
