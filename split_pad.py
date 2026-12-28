s = open("vBorn13.py", encoding="utf-8").read()
for g in ("MW3", "MW4"):
    c = s.replace("BURN 3D", f"{g} PS5").replace(".json", f"_{g.lower()}_ps5.json")
    c = c.replace("self.sync()", f'self.sync(); self.tracker.cfg["target_game"] = "{g}"')
    open(f"pad_{g.lower()}.py", "w", encoding="utf-8").write(c)
print("SPLIT_PAD_OK")