"""Offline numerical and browser checks for the campaign comparison. No game required."""
import argparse
from fractions import Fraction
import json
from math import isclose
from pathlib import Path
import re


def check(ok, context):
    if not ok:
        raise ValueError(context)


def value(number):
    return Fraction(str(number))


def rate(u, w):
    # Different representation from the page. Compute residual blocked damage.
    blocked = max(value(u["floor"]), value(u["defence"]) - value(w["ap"][u["armour"]]))
    amount = (value(w["low"]) + value(w["high"])) / 2 * max(0, 100 - blocked) / 100
    return max(amount, value(w["minimum"])) * value(w["accuracy"]) / value(w["reload"])


def verify_data(document):
    raw, = re.findall(r'<script type="application/json" id="stats">(.*?)</script>', document, re.S)
    state = json.loads(raw)
    units = {u["id"]: u for u in state["units"]}
    guns = {w["id"]: w for w in state["guns"]}
    check(len(state["units"]) == len(units) == 28 and sum(u["leader"] for u in units.values()) == 10,
          "Roster has changed")
    check([w["id"] for w in state["guns"]] == ["las", "plasma", "bolter", "cannon", "turret"],
          "Preset order changed")
    check(state["stock"] == [2.5, 2, 1] and state["other"] == [0.4, 1, 1]
          and state["guardsBase"] == 160, "Difficulty tables changed")
    check([u["base"] for u in units.values() if u["leader"]] ==
          [2000, 2000, 1875, 1800, 1800, 1630, 1500, 1310, 1000, 435], "Commander bases")
    check({u["id"]: u["gear"][1] for u in units.values() if u["gear"]} ==
          {"tyranids_warrior": 1.33333, "tyranids_warrior_hvy": 1.33333,
           "tyranids_ravener": 1.33333, "tyranids_hive_tyrant_hg_dxp3": 1.3}, "Gear targets")
    for name, hp, regen, las, cannon in (
            ("termagant", 405, 1, 5.5, 108),
            ("warrior", 1260, 2, 5.5, 108),
            ("hive_tyrant_hg_dxp3", 5000, 2.5, 3.3, 43.2),
            ("carnifex", 10000, 4, 1, 54),
            ("trygon", 16000, 6, 1, 45.36)):
        u = units["tyranids_" + name]
        check(value(u["base"]) * value(u["scale"][0]) == hp and u["regen"] == regen, name)
        check(rate(u, guns["las"]) == value(las) and rate(u, guns["cannon"]) == value(cannon),
              "Wrong baseline DPS on " + name)
    check(rate(units["tyranids_trygon"], guns["bolter"]) == value(1.25), "Minimum hit")
    return units, guns


CASES = """() => {
 const result=[];
 for(const u of units){
  $("who").value=u.id;
  $("who").dispatchEvent(new Event("change"));
  if ($("gear").hidden===Boolean(u.gear)||$("has").checked) throw Error(u.id);
  for(const on of u.gear?[false,true]:[false]){
   if ($("has").checked!==on) $("has").click();
   run(u,on);
  }
 }
 function run(u,on){
  for(let mode=0;mode<3;mode++){
   buttons("level")[mode].click();
   for(let i=0;i<guns.length;i++){
    $("reset").click();rows[i].plus.click();
    const cells=$("matrix").rows[i].cells;
    const reg=$("regen").textContent;
    const threshold=Number(cells[5].textContent);
    result.push([u.id,on,mode,guns[i].id,hitpoints,loss,extra,threshold,
                 $("life").textContent,$("salvo").textContent,reg,cells[4].textContent]);
   }
  }
 }
 return result;
}"""


def parse_display(text):
    return float("".join(text.split()).replace(",", "."))


def matrix(page, units, guns):
    rows = page.evaluate(CASES)
    check(len(rows) == len({tuple(row[:4]) for row in rows}) == 480, "Incomplete matrix")
    for uid, gear, mode, gun, hp, loss, extra, threshold, life, total, regen, per in rows:
        u, w = units[uid], guns[gun]
        health = value(u["base"]) * value(u["scale"][mode])
        if gear:
            health *= value(u["gear"][1])
        dps, recovery = rate(u, w), value(u["regen"])
        for actual, expected in ((hp, health), (loss, max(0, dps - recovery)),
                                 (extra, max(0, dps + rate(u, guns["cannon"]) - recovery))):
            check(isclose(actual, expected, abs_tol=1e-8), (uid, gun, gear, mode, actual, float(expected)))
        check(threshold == recovery // dps + 1, (uid, gun, threshold))
        for text, expected, err in ((life, health, .050001), (per, dps, .005001),
                                    (total, dps, .005001), (regen, recovery, .005001)):
            check(abs(parse_display(text) - expected) < err, (uid, gun, text, float(expected)))


WIDTHS = (320, 360, 390, 416, 540, 768, 775, 776, 820, 930, 931, 960, 1280, 1600)


def heroes(page, units, guns):
    roster = [u for u in units.values() if u["leader"]]
    page.reload()
    page.click("[data-case='0']")
    page.click("#heroes summary")
    page.click("#league tr:nth-child(2) button")
    check(page.input_value("#against") == roster[1]["id"] and
          "".join(page.inner_text("#compare").split()).endswith("безулучшений—4328ОЗ."),
          "Select second series by name")
    page.select_option("#against", roster[0]["id"])
    check("совпадают" in page.inner_text("#compare"), "Equal curves")
    page.click("#has")
    check("совпадают" not in page.inner_text("#compare"), "Gear leaked to benchmark")
    rows = page.evaluate("""() => {
        const out=[];
        for (let m=0;m<3;m++) {
          buttons("level")[m].click();
          for(let i=0;i<guns.length;i++){
            $("reset").click();rows[i].plus.click();
            for(const h of heroRows){
              $("against").value=h.u.id;
              for(const b of buttons("time")){
                b.click();
                const path=$("extraPath").getAttribute("d");
                const height=$("graph").clientHeight, width=$("graph").clientWidth;
                const f=path.match(/[0-9.]+/g).map(Number);
                if(f.length!==6 || f[0]!==45 || f[1]!==16 || f[4]!==width-5)throw Error(path);
                out.push([m,guns[i].id,h.u.id,span,(f[2]-45)/(width-50),
                    (height-28-f[5])/(height-44),h.cells.map(c=>c.textContent)]);
              }
            }
          }
        }
        return out;
    }""")
    check(len(rows) == len({tuple(row[:4]) for row in rows}) == 450, "Incomplete commander comparison")
    for mode, gun, uid, seconds, x, remaining, cells in rows:
        u = units[uid]
        hp = value(u["base"]) * value(u["scale"][mode])
        net = max(0, rate(u, guns[gun]) - value(u["regen"]))
        t = hp / net if net else None
        check(isclose(x, min(1, t / seconds) if t else 1, abs_tol=1e-8), ("time", uid, gun, x))
        check(isclose(remaining, max(0, 1 - seconds * net / hp), abs_tol=1e-8), ("hp", uid, gun))
        for text, expected, err in zip(cells[:3], (hp, u["regen"], net), (.050001, .005001, .005001)):
            check(abs(parse_display(text) - expected) < err, ("row", uid, gun, expected, text))
        check(cells[3] == "—" if t is None else abs(parse_display(cells[3][:-2]) - t) < .050001,
              ("duration", uid, gun, t, cells[3]))


def controls(page):
    page.reload()
    check(page.inner_text("#name") == "Тригон" and page.inner_text("#loadout") == "Лазган × 4",
          "Initial example")
    check("398,4" in page.inner_text("#compare"), "One minute result")
    page.click("[data-case='0']")
    check(parse_display(page.inner_text("#life")) == 5000 and
          parse_display(page.inner_text("#salvo")) == 13.2, "Opening")
    page.click("#has")
    check(parse_display(page.inner_text("#life")) == 6500, "Carapace")
    page.click("[data-case='1']")
    check(parse_display(page.inner_text("#life")) == 1260 and
          parse_display(page.inner_text("#salvo")) == 42.24, "Warrior example")
    page.click("#has")
    check(parse_display(page.inner_text("#life")) == 1680, "Warrior upgrade")
    page.click("[data-case='2']")
    check(page.is_hidden("#gear") and parse_display(page.inner_text("#salvo")) == 1.25, "Carnifex")
    page.click("[data-case='3']")
    for level, life in enumerate([16000, 14400, 8000]):
        page.click(f"[data-level='{level}']")
        check(parse_display(page.inner_text("#life")) == life, level)
    page.click("[data-level='0']")
    for t in (30, 180, 60):
        page.click(f"[data-time='{t}']")
        label = page.inner_text("#compare")
        check(label.startswith(f"Через {t} с") and label == page.get_attribute("#graph", "aria-label"),
              "Time and accessible chart summary")
    page.press(".row:first-child button:last-child", "Enter")
    page.press(".row:first-child button:last-child", "Space")
    check(page.inner_text("#verdict") == "Урон равен восстановлению", "Tie at six")
    page.click(".row:first-child button:last-child")
    check(page.inner_text("#verdict").endswith("1 ОЗ/с"), "Threshold at seven")
    page.click("#reset")
    check(page.is_disabled("#reset") and page.inner_text("#verdict") == "Гвардия не ведёт огонь",
          "Reset")
    page.evaluate("""() => {
      $("heroes").open=true;$("numbers").open=true;$("about").open=true;
      for(const row of rows){
        for(let i=0;i<20;i++)row.plus.click();
        if(!row.plus.disabled||row.total.textContent!=="16") throw Error("Upper limit");
      }
    }""")
    for w in WIDTHS:
        page.set_viewport_size({"width": w, "height": 800})
        errors = page.evaluate("""() => {
          const problems=[];
          for (const id of ["tyranids_trygon","dark_eldar_leader_archon_hg_dxp3",
                            "tyranids_hive_tyrant_hg_dxp3","tyranids_warrior"]){
            $("who").value=id;$("who").dispatchEvent(new Event("change"));
            if(!$("gear").hidden) $("has").click();
            const chart=$("graph");
            if(chart.clientWidth<200||chart.viewBox.baseVal.width!==chart.clientWidth||
               /NaN|Infinity/.test(chart.innerHTML))problems.push("graph "+id);
            if(document.documentElement.scrollWidth>innerWidth)problems.push("document "+id);
            for(const e of document.querySelectorAll(".panel,details,.row,.kpi>div,.keys,header,.weapons")){
              if(e.scrollWidth>e.clientWidth+1)problems.push(e.className||e.tagName);
            }
          }
          return problems;
        }""")
        check(not errors, (w, errors))
        if w in (320, 390, 775):
            page.click("a[href='#edit']")
            check(page.url.endswith("#edit"), "Mobile edit link")
            page.click("#outcome")
            check(page.url.endswith("#result"), "Mobile return link")
    page.click("#reset")
    check(page.evaluate("rows.every(r=>r.total.textContent==='0'&&r.minus.disabled)"), "Minima")


def run(path):
    from playwright.sync_api import sync_playwright
    units, guns = verify_data(path.read_text(encoding="utf-8"))
    failures = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 1200, "height": 850}, offline=True)
            page.set_default_timeout(5000)
            page.on("pageerror", lambda e: failures.append(str(e)))
            page.on("request", lambda r: None if r.url.startswith("file:") else failures.append(r.url))
            page.goto(path.resolve().as_uri())
            matrix(page, units, guns)
            heroes(page, units, guns)
            controls(page)
            check(not failures, failures)
        finally:
            browser.close()
    print(f"GUARD PASS | 480 comparisons, 450 commander curves, 4 presets, thresholds, keyboard, reset, {len(WIDTHS)} widths")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("page", type=Path)
    run(parser.parse_args().page)
