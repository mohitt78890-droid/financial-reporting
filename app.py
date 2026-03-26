from flask import Flask, request, send_file
import pandas as pd
import os
import uuid

app = Flask(__name__)

UPLOAD_FOLDER = "/tmp/uploads"
OUTPUT_FOLDER = "/tmp/outputs"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(OUTPUT_FOLDER, exist_ok=True)

def process_files(raw_path, agent_path, old_path):
    raw = pd.read_csv(raw_path)
    agents = pd.read_csv(agent_path)
    old = pd.read_csv(old_path)
    
    def find_column(df, keywords):
        for col in df.columns:
            for key in keywords:
                if key.lower() in col.lower():
                    return col
        return None
    
    col_user = find_column(raw, ["fromto", "user", "username"])
    col_amount = find_column(raw, ["amount", "amt", "value"])
    col_type = find_column(raw, ["type", "dr/cr", "transaction"])
    
    raw[col_amount] = pd.to_numeric(raw[col_amount], errors="coerce").fillna(0)
    raw[col_type] = raw[col_type].str.lower()
    
    deposit = raw[raw[col_type].str.contains("debit|dr", case=False)]
    withdrawal = raw[raw[col_type].str.contains("credit|cr", case=False)]
    
    deposit_group = deposit.groupby(col_user)[col_amount].sum().reset_index()
    deposit_group.columns = ["Fromto", "Deposit"]
    
    withdrawal_group = withdrawal.groupby(col_user)[col_amount].sum().reset_index()
    withdrawal_group.columns = ["Fromto", "Withdrawal"]
    
    final = pd.merge(deposit_group, withdrawal_group, on="Fromto", how="outer").fillna(0)
    final = pd.merge(final, agents, on="Fromto", how="left")
    final["Agent"] = final["Agent"].fillna("Unassigned")
    
    agent_report = final.groupby("Agent").agg({
        "Deposit": "sum",
        "Withdrawal": "sum",
        "Fromto": "nunique"
    }).reset_index()
    agent_report.rename(columns={"Fromto": "Customers"}, inplace=True)
    agent_report["Business"] = agent_report["Deposit"] - agent_report["Withdrawal"]
    
    output_path = os.path.join(OUTPUT_FOLDER, f"report_{uuid.uuid4().hex}.xlsx")
    with pd.ExcelWriter(output_path) as writer:
        final.to_excel(writer, sheet_name="Final", index=False)
        agent_report.to_excel(writer, sheet_name="Agents", index=False)
    
    return output_path

@app.route("/")
def home():
    return "🚀 Financial Reporting API Running"

@app.route("/upload", methods=["POST"])
def upload():
    raw = request.files['raw']
    agents = request.files['agents']
    old = request.files['old']
    
    raw_path = os.path.join(UPLOAD_FOLDER, raw.filename)
    agent_path = os.path.join(UPLOAD_FOLDER, agents.filename)
    old_path = os.path.join(UPLOAD_FOLDER, old.filename)
    
    raw.save(raw_path)
    agents.save(agent_path)
    old.save(old_path)
    
    output = process_files(raw_path, agent_path, old_path)
    return send_file(output, as_attachment=True)

if __name__ == "__main__":
    port = int(os.getenv("PORT", 8000))
    app.run(host="0.0.0.0", port=port, debug=False)
