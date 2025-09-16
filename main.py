# app.py
import streamlit as st
import pandas as pd
import random
from typing import Dict, List, Optional, Set

# -------------------------
# Exceptions
# -------------------------
class AssignmentError(Exception):
    pass

# -------------------------
# Helpers - read & normalize sheet
# -------------------------
def normalize_staff_df(df: pd.DataFrame) -> pd.DataFrame:
    name_col = next((c for c in df.columns if "name" in str(c).lower()), df.columns[0])
    rm_col = next((c for c in df.columns if "registration" in str(c).lower()), None)
    inv_col = next((c for c in df.columns if "invigilator" in str(c).lower()), None)
    shift_cols = [c for c in df.columns if "shift" in str(c).lower()]

    if not shift_cols:
        for n in range(1, 6):
            cname = f"Shift {n}"
            if cname in df.columns:
                shift_cols.append(cname)

    out = pd.DataFrame()
    out["Name"] = df[name_col].astype(str).str.strip()

    def detect_role(row):
        if rm_col and pd.notna(row.get(rm_col)):
            return "RM"
        if inv_col and pd.notna(row.get(inv_col)):
            return "INVG"
        return "INVG"

    out["Role"] = df.apply(detect_role, axis=1)
    out["Grade"] = df[inv_col] if inv_col in df.columns else pd.NA

    for sc in shift_cols:
        colname = str(sc).strip()

        def to_yes(v):
            if pd.isna(v): return "NO"
            try:
                s = str(v).strip().upper()
                return "YES" if s in ("YES", "Y", "TRUE") else "NO"
            except:
                return "NO"

        out[colname] = df[sc].apply(to_yes)

    if not shift_cols:
        for i in range(1, 4):
            out[f"Shift {i}"] = "YES"
    else:
        for i in range(1, 4):
            cname = f"Shift {i}"
            if cname not in out.columns:
                out[cname] = "YES"

    out = out[out["Name"].str.strip() != ""].drop_duplicates(subset=["Name"]).reset_index(drop=True)
    return out

# -------------------------
# Assignment respecting role config
# -------------------------
def assign_shift_custom(
    staff_df: pd.DataFrame,
    role_config: Dict[str, List[str]],
    shift_col: str,
    prev_assignment: Optional[Dict[str, List[str]]] = None,
    max_ops: int = 200000
) -> Dict[str, List[str]]:
    rm_pool = [n for n, r in zip(staff_df["Name"], staff_df["Role"])
               if r == "RM" and staff_df.loc[staff_df["Name"]==n, shift_col].iloc[0] == "YES"]
    inv_pool = [n for n, r in zip(staff_df["Name"], staff_df["Role"])
                if r == "INVG" and staff_df.loc[staff_df["Name"]==n, shift_col].iloc[0] == "YES"]
    all_pool = [n for n in staff_df["Name"].tolist()
                if staff_df.loc[staff_df["Name"]==n, shift_col].iloc[0] == "YES"]

    labs_list = list(role_config.keys())
    prev_map = {lab: set(prev_assignment.get(lab, [])) for lab in (prev_assignment or {})}

    used: Set[str] = set()
    assignment: Dict[str, List[str]] = {}
    ops = 0

    def backtrack(index: int) -> bool:
        nonlocal ops, used, assignment
        ops += 1
        if ops > max_ops:
            return False
        if index >= len(labs_list):
            return True

        lab = labs_list[index]
        slots = role_config[lab]
        assignment[lab] = []

        def fill_slot(slot_idx: int) -> bool:
            if slot_idx >= len(slots):
                return True

            role = slots[slot_idx]
            if role == "Registration Manager":
                pool = rm_pool
            elif role == "Invigilator":
                pool = inv_pool
            else:  # Any
                pool = all_pool

            choices = [c for c in pool if c not in used and c not in prev_map.get(lab, set())]
            random.shuffle(choices)

            for person in choices:
                used.add(person)
                assignment[lab].append(person)
                if fill_slot(slot_idx + 1):
                    return True
                used.remove(person)
                assignment[lab].pop()
            return False

        if fill_slot(0):
            return backtrack(index + 1)
        del assignment[lab]
        return False

    if not backtrack(0):
        raise AssignmentError(f"Failed to assign labs for {shift_col}")
    return assignment

# -------------------------
# Generate full day with dynamic roles
# -------------------------
def generate_day_with_roles(staff_df: pd.DataFrame, role_config_all: Dict[str, Dict[str, List[str]]]):
    shifts = ["Shift 1", "Shift 2", "Shift 3"]
    prev = None
    results = []
    for shift in shifts:
        rcfg = role_config_all.get(shift, {})
        if not rcfg:
            continue
        ass = assign_shift_custom(staff_df, rcfg, shift, prev_assignment=prev)
        results.append(ass)
        prev = ass
    return results

# -------------------------
# Streamlit UI
# -------------------------
st.title("📋 Duty Chart Generator (Dynamic Roles)")

uploaded = st.file_uploader("Upload Staff Excel", type=["xlsx"])
if uploaded:
    raw = pd.read_excel(uploaded, sheet_name=0)
    staff_df = normalize_staff_df(raw)
    st.write("Staff preview:")
    st.dataframe(staff_df.head(20))

    col1, col2, col3 = st.columns(3)
    with col1:
        labs_shift1 = st.number_input("Labs in Shift 1", min_value=0, value=2, step=1)
    with col2:
        labs_shift2 = st.number_input("Labs in Shift 2", min_value=0, value=2, step=1)
    with col3:
        labs_shift3 = st.number_input("Labs in Shift 3", min_value=0, value=2, step=1)

    labs_per_shift = {
        "Shift 1": labs_shift1,
        "Shift 2": labs_shift2,
        "Shift 3": labs_shift3,
    }

    st.subheader("📝 Define Roles per Lab per Shift")
    role_config: Dict[str, Dict[str, List[str]]] = {}

    for shift_name, lab_count in labs_per_shift.items():
        role_config[shift_name] = {}
        for i in range(1, lab_count+1):
            lab_name = f"Lab {i}"
            st.markdown(f"**{shift_name} - {lab_name}**")
            num_slots = st.number_input(f"How many faculties in {shift_name} {lab_name}?", min_value=1, max_value=10, value=3, step=1, key=f"{shift_name}_{lab_name}_slots")
            roles = []
            for s in range(num_slots):
                role_choice = st.selectbox(
                    f"{shift_name} {lab_name} - Faculty {s+1} Role",
                    ["Registration Manager", "Invigilator", "Any"],
                    key=f"{shift_name}_{lab_name}_role{s}"
                )
                roles.append(role_choice)
            role_config[shift_name][lab_name] = roles

    if st.button("Generate Duty Chart"):
        try:
            assignments = generate_day_with_roles(staff_df, role_config)

            # Staff-centric records
            staff_records = {
                name: {
                    "S.NO": idx+1,
                    "NAME": name,
                    "SHIFT 1": "", "ROLE 1": "",
                    "SHIFT 2": "", "ROLE 2": "",
                    "SHIFT 3": "", "ROLE 3": ""
                }
                for idx, name in enumerate(staff_df["Name"])
            }

            for shift_idx, ass in enumerate(assignments, start=1):
                shift_name = f"Shift {shift_idx}"
                for lab, persons in ass.items():
                    roles_for_lab = role_config.get(shift_name, {}).get(lab, [])
                    for person, role in zip(persons, roles_for_lab):
                        staff_records[person][shift_name] = lab
                        staff_records[person][f"ROLE {shift_idx}"] = role

            out_df = pd.DataFrame(staff_records.values())
            st.success("✅ Duty chart generated")
            st.dataframe(out_df)

            out_df.to_excel("duty_chart.xlsx", index=False)
            with open("duty_chart.xlsx", "rb") as f:
                st.download_button("Download duty_chart.xlsx", f, file_name="duty_chart.xlsx")
        except AssignmentError as e:
            st.error(f"❌ Could not generate duty chart: {e}")
