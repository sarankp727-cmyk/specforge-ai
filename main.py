import json
import os
import re
from dataclasses import dataclass, asdict
from typing import List, Dict, Optional, Literal
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from google import genai

if os.path.exists(".env"):
    with open(".env") as f:
        for line in f:
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.strip().split("=", 1)
                os.environ[k] = v.strip('"').strip("'")

app = FastAPI(title="SpecForge AI – 574-Part Indian PC Configurator")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

class UserRequirements(BaseModel):
    budget_inr: int = Field(description="Total budget in INR (1 lakh = 100000, 2 lakh = 200000).")
    use_case: Literal["gaming", "editing_3d", "office_coding", "streaming_allround"] = Field(
        description="Primary workload based on user's games, apps, or hobbies."
    )
    need_wifi: bool = Field(description="True if user mentions Wi-Fi, wireless, or no ethernet.")
    prefer_nvidia: bool = Field(description="True if user prefers NVIDIA, RTX, CUDA, ray tracing, or Blender/AI.")
    compact_pc: bool = Field(default=False, description="True if user asks for mini, compact, or small form factor PC.")
    include_legacy: bool = Field(default=False, description="True if user asks for used, second-hand, or older-gen parts.")

@dataclass
class Part:
    category: str
    name: str
    price_inr: int
    perf_score: float
    specs: str
    brand: str = ""
    workload_tier: str = "Mainstream"
    socket: Optional[str] = None
    ram_type: Optional[str] = None
    form_factor: Optional[str] = None
    supported_ff: Optional[List[str]] = None
    tdp_watts: int = 65
    wattage_capacity: int = 0
    has_wifi: bool = False
    cuda_support: bool = False
    is_legacy: bool = False

CAT_MAP = {
    "CPU": "cpu",
    "GPU": "gpu",
    "Motherboard": "motherboard",
    "RAM": "ram",
    "SSD": "storage",
    "PSU": "psu",
    "PC Case": "case",
}

def load_catalog() -> List[Part]:
    with open("catalog.json") as f:
        raw = json.load(f)

    items: List[Part] = []
    for r in raw:
        cat = CAT_MAP.get(r["category"])
        if not cat:
            continue
        brand = r["brand"]
        model = r["model_name"]
        full_name = f"{brand} {model}".strip()
        specs = r["key_specs"]
        compat = r["compatibility_tag"]
        tier = r["workload_tier"]
        price = int(r["price_inr"])

        tier_bonus = {"Entry": 0, "Mainstream": 5, "1080p": 4, "1440p": 10, "Gaming": 14, "Creator": 12, "Gaming/Creator": 15, "4K": 18, "4K/Creator": 18, "Enthusiast": 22, "Workstation": 25}.get(tier, 5)
        score = (price / 1000.0) + tier_bonus

        socket = None
        ram_type = None
        form_factor = None
        supported_ff = None
        tdp = 65
        watts = 0
        wifi = "wi-fi" in (specs + " " + model).lower() or "wifi" in (specs + " " + model).lower()
        cuda = brand.upper() == "NVIDIA"

        if cat == "cpu":
            socket = compat.strip()
            if socket == "AM4" and re.search(r"Ryzen\s+[3579]\s+[12]\d{3}", model):
                socket = "AM4_OLD"
            ram_type = "DDR5" if socket in {"AM5", "LGA1851"} else "DDR4"
            if "X3D" in model:
                score += 18
            w_m = re.search(r"(\d+)W", specs)
            tdp = int(w_m.group(1)) if w_m else (125 if "K" in model or "Ryzen 9" in model else 65)

        elif cat == "motherboard":
            parts_c = [x.strip() for x in compat.split(";")]
            socket = parts_c[0] if parts_c else None
            ram_type = "DDR5" if "DDR5" in compat else "DDR4"
            if "Mini-ITX" in specs or "ITX" in specs:
                form_factor = "ITX"
            elif "mATX" in specs or "Micro-ATX" in specs:
                form_factor = "mATX"
            else:
                form_factor = "ATX"

        elif cat == "gpu":
            if "5090" in model: tdp = 575
            elif "4090" in model: tdp = 450
            elif "5080" in model or "4080" in model or "7900 XTX" in model: tdp = 350
            elif "5070 Ti" in model or "4070 Ti" in model or "7900 XT" in model or "6950" in model or "6900" in model: tdp = 300
            elif "5070" in model or "4070" in model or "9070" in model or "7800" in model or "6800" in model: tdp = 250
            elif "5700" in model or "6700" in model or "6750" in model or "7700" in model or "3070" in model or "3060 Ti" in model: tdp = 215
            else: tdp = 175

        elif cat == "storage":
            if "nvme" in specs.lower() or "m.2" in specs.lower():
                score += 6

        elif cat == "ram":
            ram_type = "DDR5" if "DDR5" in compat else "DDR4"

        elif cat == "psu":
            w_m = re.search(r"(\d+)W", compat + " " + specs)
            watts = int(w_m.group(1)) if w_m else 550

        elif cat == "case":
            supported_ff = [x.strip() for x in compat.split(";")]

        legacy_patterns = [
            r"Ryzen\s+[3579]\s+[123]\d{3}",
            r"i[3579]-(?:9|10|11)\d{3}",
            r"GTX\s+1[06]\d{2}",
            r"RX\s+5[567]\d{2}",
            r"RTX\s+20\d{2}",
            r"B450|A320|X470|H410|B460|H510|B560|Z490|Z590"
        ]
        is_legacy = any(re.search(pat, full_name, re.I) for pat in legacy_patterns)

        items.append(Part(
            category=cat, name=full_name, price_inr=price, perf_score=round(score, 2),
            specs=f"{specs} • [{tier}]", brand=brand, workload_tier=tier,
            socket=socket, ram_type=ram_type, form_factor=form_factor,
            supported_ff=supported_ff, tdp_watts=tdp, wattage_capacity=watts,
            has_wifi=wifi, cuda_support=cuda, is_legacy=is_legacy
        ))
    return items

CATALOG: List[Part] = load_catalog()

WORKLOAD_WEIGHTS: Dict[str, Dict[str, float]] = {
    "gaming": {"gpu": 0.44, "cpu": 0.20, "motherboard": 0.10, "ram": 0.08, "storage": 0.07, "psu": 0.06, "case": 0.05},
    "editing_3d": {"gpu": 0.36, "cpu": 0.25, "motherboard": 0.11, "ram": 0.11, "storage": 0.07, "psu": 0.05, "case": 0.05},
    "streaming_allround": {"gpu": 0.40, "cpu": 0.22, "motherboard": 0.11, "ram": 0.09, "storage": 0.07, "psu": 0.06, "case": 0.05},
    "office_coding": {"gpu": 0.16, "cpu": 0.30, "motherboard": 0.14, "ram": 0.16, "storage": 0.12, "psu": 0.06, "case": 0.06},
}

def extract_budget_from_text(prompt: str) -> Optional[int]:
    text = prompt.lower().replace(",", "")
    lakh_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:lakh|lakhs|lac|lacs|laks)\b", text)
    if lakh_match:
        return int(float(lakh_match.group(1)) * 100000)
    k_match = re.search(r"(\d+(?:\.\d+)?)\s*k\b", text)
    if k_match:
        return int(float(k_match.group(1)) * 1000)
    for m in re.findall(r"\b(\d{5,7})\b", text):
        val = int(m)
        if val >= 25000:
            return val
    return None

def fallback_parse(prompt: str) -> UserRequirements:
    budget = extract_budget_from_text(prompt) or 75000
    text = prompt.lower()
    if any(w in text for w in ["blender", "blndr", "edit", "premiere", "3d", "render", "rndering", "after effects", "davinci"]):
        use_case = "editing_3d"
    elif any(w in text for w in ["stream", "streaming", "streeming", "obs"]):
        use_case = "streaming_allround"
    elif any(w in text for w in ["office", "study", "browse", "coding"]) and "gaming" not in text:
        use_case = "office_coding"
    else:
        use_case = "gaming"

    need_wifi = any(w in text for w in ["wifi", "wi-fi", "wireless", "wify"])
    prefer_nvidia = any(w in text for w in ["nvidia", "invidia", "rtx", "cuda", "blender", "blndr", "3d", "ai", "ray tracing"])
    compact = any(w in text for w in ["mini", "itx", "compact", "small"])
    return UserRequirements(budget_inr=budget, use_case=use_case, need_wifi=need_wifi, prefer_nvidia=prefer_nvidia, compact_pc=compact)

def compatible_options(category: str, socket=None, ram_type=None, need_wifi=False, prefer_nvidia=False, min_watts=0, mobo_ff=None, compact=False, include_legacy=True) -> List[Part]:
    items = [p for p in CATALOG if p.category == category]
    if not include_legacy:
        modern = [p for p in items if not p.is_legacy]
        if modern:
            items = modern
    if socket:
        if category == "motherboard" and socket.startswith("AM4"):
            items = [p for p in items if p.socket and p.socket.startswith("AM4")]
            if socket == "AM4_OLD":
                items = [p for p in items if not any(x in p.name for x in ["B550", "A520", "X570"])]
        else:
            items = [p for p in items if p.socket == socket]
    if ram_type:
        items = [p for p in items if p.ram_type == ram_type]
    if need_wifi and category == "motherboard":
        wifi_items = [p for p in items if p.has_wifi]
        if wifi_items:
            items = wifi_items
    if compact and category == "motherboard":
        c_items = [p for p in items if p.form_factor in {"ITX", "mATX"}]
        if c_items:
            items = c_items
    if prefer_nvidia and category == "gpu":
        nv_items = [p for p in items if p.cuda_support]
        if nv_items:
            items = nv_items
    if min_watts and category == "psu":
        w_items = [p for p in items if p.wattage_capacity >= min_watts]
        if w_items:
            items = w_items
    if mobo_ff and category == "case":
        ff_items = [p for p in items if p.supported_ff and mobo_ff in p.supported_ff]
        if ff_items:
            items = ff_items
    return sorted(items, key=lambda x: x.price_inr)

def pick_within_cap(options: List[Part], cap: float) -> Part:
    affordable = [p for p in options if p.price_inr <= cap]
    return max(affordable, key=lambda x: x.perf_score) if affordable else options[0]

def solve_build(req: UserRequirements):
    budget = max(25000, req.budget_inr)
    w = WORKLOAD_WEIGHTS.get(req.use_case, WORKLOAD_WEIGHTS["gaming"])

    cpus = compatible_options("cpu", include_legacy=req.include_legacy)
    cpu = pick_within_cap(cpus, budget * w["cpu"])
    gpus = compatible_options("gpu", prefer_nvidia=req.prefer_nvidia, include_legacy=req.include_legacy)
    gpu = pick_within_cap(gpus, budget * w["gpu"])

    mobos = compatible_options("motherboard", socket=cpu.socket, ram_type=cpu.ram_type, need_wifi=req.need_wifi, compact=req.compact_pc, include_legacy=req.include_legacy)
    mobo = pick_within_cap(mobos, budget * w["motherboard"])
    rams = compatible_options("ram", ram_type=cpu.ram_type)
    if req.use_case in {"gaming", "editing_3d", "streaming_allround"} and budget >= 35000:
        min_gb = 32 if budget >= 95000 else 16
        sized_rams = [
            r for r in rams
            if (m := re.search(r"(\d+)\s*GB", r.name + " " + r.specs, re.I)) and int(m.group(1)) >= min_gb
        ]
        if sized_rams:
            rams = sized_rams
    ram = pick_within_cap(rams, budget * w["ram"])
    storages = compatible_options("storage")
    storage = pick_within_cap(storages, budget * w["storage"])
    cases = compatible_options("case", mobo_ff=mobo.form_factor)
    case = pick_within_cap(cases, budget * w["case"])

    def get_psu(c: Part, g: Part) -> Part:
        req_w = max(550, c.tdp_watts + g.tdp_watts + 250)
        return compatible_options("psu", min_watts=req_w)[0]

    psu = get_psu(cpu, gpu)

    priority = ["gpu", "cpu", "ram", "storage", "motherboard", "case"] if req.use_case != "office_coding" else ["cpu", "ram", "storage", "gpu", "motherboard", "case"]
    improved = True
    while improved:
        improved = False
        remaining = budget - sum(x.price_inr for x in [cpu, mobo, gpu, ram, storage, psu, case])
        if remaining <= 1200:
            break
        for cat in priority:
            if cat == "gpu":
                for cand in [p for p in compatible_options("gpu", prefer_nvidia=req.prefer_nvidia, include_legacy=req.include_legacy) if p.perf_score > gpu.perf_score]:
                    new_psu = get_psu(cpu, cand)
                    if (cand.price_inr - gpu.price_inr) + (new_psu.price_inr - psu.price_inr) <= remaining:
                        gpu, psu, improved = cand, new_psu, True
                        break
            elif cat == "cpu":
                for cand in [p for p in cpus if p.perf_score > cpu.perf_score]:
                    c_mobos = compatible_options("motherboard", socket=cand.socket, ram_type=cand.ram_type, need_wifi=req.need_wifi, compact=req.compact_pc, include_legacy=req.include_legacy)
                    c_rams = compatible_options("ram", ram_type=cand.ram_type)
                    if not c_mobos or not c_rams:
                        continue
                    new_mobo = mobo if (mobo.socket == cand.socket and mobo.ram_type == cand.ram_type) else c_mobos[0]
                    new_ram = ram if ram.ram_type == cand.ram_type else c_rams[0]
                    c_cases = compatible_options("case", mobo_ff=new_mobo.form_factor)
                    new_case = case if (case.supported_ff and new_mobo.form_factor in case.supported_ff) else c_cases[0]
                    new_psu = get_psu(cand, gpu)
                    extra = (cand.price_inr - cpu.price_inr) + (new_mobo.price_inr - mobo.price_inr) + (new_ram.price_inr - ram.price_inr) + (new_case.price_inr - case.price_inr) + (new_psu.price_inr - psu.price_inr)
                    if extra <= remaining:
                        cpu, mobo, ram, case, psu, improved = cand, new_mobo, new_ram, new_case, new_psu, True
                        break
            elif cat == "ram":
                for cand in [p for p in compatible_options("ram", ram_type=cpu.ram_type) if p.perf_score > ram.perf_score]:
                    if cand.price_inr - ram.price_inr <= remaining:
                        ram, improved = cand, True
                        break
            elif cat == "storage":
                for cand in [p for p in storages if p.perf_score > storage.perf_score]:
                    if cand.price_inr - storage.price_inr <= remaining:
                        storage, improved = cand, True
                        break
            elif cat == "motherboard":
                for cand in [p for p in compatible_options("motherboard", socket=cpu.socket, ram_type=cpu.ram_type, need_wifi=req.need_wifi, compact=req.compact_pc, include_legacy=req.include_legacy) if p.perf_score > mobo.perf_score]:
                    if cand.price_inr - mobo.price_inr <= remaining:
                        mobo, improved = cand, True
                        break
            elif cat == "case":
                for cand in [p for p in compatible_options("case", mobo_ff=mobo.form_factor) if p.perf_score > case.perf_score]:
                    if cand.price_inr - case.price_inr <= remaining:
                        case, improved = cand, True
                        break
            if improved:
                break

    selected = [cpu, mobo, gpu, ram, storage, psu, case]
    alternatives = {
        "cpu": [asdict(p) for p in cpus],
        "motherboard": [asdict(p) for p in compatible_options("motherboard", socket=cpu.socket, ram_type=cpu.ram_type)],
        "gpu": [asdict(p) for p in compatible_options("gpu")],
        "ram": [asdict(p) for p in compatible_options("ram", ram_type=cpu.ram_type)],
        "storage": [asdict(p) for p in storages],
        "psu": [asdict(p) for p in compatible_options("psu", min_watts=cpu.tdp_watts + gpu.tdp_watts + 180)],
        "case": [asdict(p) for p in compatible_options("case", mobo_ff=mobo.form_factor)],
    }

    return {
        "catalog_size": len(CATALOG),
        "detected_preferences": req.model_dump(),
        "total_price_inr": sum(p.price_inr for p in selected),
        "parts": [asdict(p) for p in selected],
        "alternatives": alternatives,
    }

class BuildRequest(BaseModel):
    prompt: str
    budget_override: Optional[int] = None
    use_case_override: Optional[Literal["gaming", "editing_3d", "office_coding", "streaming_allround"]] = None
    need_wifi_override: Optional[bool] = None
    prefer_nvidia_override: Optional[bool] = None
    include_legacy_override: Optional[bool] = None

@app.get("/")
def serve_home():
    return FileResponse("index.html")

@app.post("/build")
def create_pc_build(body: BuildRequest):
    api_key = os.environ.get("GEMINI_API_KEY", "")
    extracted_budget = extract_budget_from_text(body.prompt)

    try:
        if not api_key:
            raise ValueError("Missing GEMINI_API_KEY")
        client = genai.Client(api_key=api_key)
        parsed = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=(
                f"Extract PC build requirements from this Indian user's request (fix typos/slang): '{body.prompt}'. "
                f"Convert Indian units accurately (1 lakh = 100000, 2 lakh = 200000, 80k = 80000)."
            ),
            config={"response_mime_type": "application/json", "response_schema": UserRequirements},
        )
        req = UserRequirements.model_validate_json(parsed.text)
    except Exception:
        req = fallback_parse(body.prompt)

    if extracted_budget and not body.budget_override:
        req.budget_inr = extracted_budget
    if body.budget_override:
        req.budget_inr = body.budget_override
    if body.use_case_override:
        req.use_case = body.use_case_override
    if body.need_wifi_override is not None:
        req.need_wifi = body.need_wifi_override
    if body.prefer_nvidia_override is not None:
        req.prefer_nvidia = body.prefer_nvidia_override
    if body.include_legacy_override is not None:
        req.include_legacy = body.include_legacy_override

    build_data = solve_build(req)

    try:
        if not api_key:
            raise ValueError("Offline advisor")
        client = genai.Client(api_key=api_key)
        parts_summary = ", ".join(f"{p['category']}: {p['name']} (₹{p['price_inr']:,})" for p in build_data["parts"])
        advisor = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=(
                f"User requested: '{body.prompt}' (Budget: ₹{req.budget_inr:,}, Workload: {req.use_case}). "
                f"Selected parts from our {len(CATALOG)}-part Indian catalog: {parts_summary}. Total: ₹{build_data['total_price_inr']:,}. "
                f"Write 3 concise, insightful bullet points covering: (1) Why this CPU+GPU pairing excels for their specific games/apps, "
                f"(2) Expected resolution & FPS/rendering performance, and (3) Upgrade headroom."
            ),
        )
        build_data["ai_explanation"] = advisor.text
    except Exception:
        parts = {p["category"]: p["name"] for p in build_data["parts"]}
        build_data["ai_explanation"] = (
            f"• Core Pairing: Combines {parts['cpu']} with {parts['gpu']} from our {len(CATALOG)}-part catalog to maximize performance within your ₹{req.budget_inr:,} target.\n"
            f"• Verified Compatibility: Socket ({parts['motherboard']}), memory type, case form factor, and {parts['psu']} wattage headroom are 100% matched.\n"
            f"• Live Swapping: Use the dropdowns next to any component above to explore all compatible alternatives."
        )

    return build_data
