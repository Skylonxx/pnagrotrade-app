import streamlit as st
import pandas as pd
import numpy as np
import re
from difflib import get_close_matches
import io

st.set_page_config(page_title="PN AGRO TRADE - ระบบจัดการสต็อก", page_icon="🐾", layout="centered")

st.title("🐾 PN AGRO TRADE Auto-Billing")
st.markdown("อัปโหลดไฟล์ยอดขายและสต็อกเพื่อตัดสต็อกและสร้างบิลนำเข้า SilomPOS อัตโนมัติ")

col1, col2 = st.columns(2)
with col1:
    sales_file = st.file_uploader("📂 อัปโหลดไฟล์ 'ยอดขาย' (CSV/XLSX)", type=['csv', 'xlsx'])
with col2:
    stock_file = st.file_uploader("📂 อัปโหลดไฟล์ 'สต็อก' (CSV/XLSX)", type=['csv', 'xlsx'])

def load_data(file, skip):
    if file.name.endswith('.csv'): return pd.read_csv(file, skiprows=skip)
    else: return pd.read_excel(file, skiprows=skip)

if sales_file and stock_file:
    if st.button("🚀 เริ่มประมวลผลข้อมูล", use_container_width=True, type="primary"):
        with st.spinner('กำลังคำนวณและตัดสต็อก... โปรดรอสักครู่'):
            
            sales_df = load_data(sales_file, 7)
            stock_df = load_data(stock_file, 1)

            sales_df = sales_df.dropna(subset=['รหัสสินค้า', 'ชื่อสินค้า'], how='all')
            sales_df['รหัสสินค้า'] = sales_df['รหัสสินค้า'].astype(str).str.replace(r'\.0$', '', regex=True)
            stock_df['รหัสสินค้า'] = stock_df['รหัสสินค้า'].astype(str).str.replace(r'\.0$', '', regex=True)
            stock_df['Barcode'] = stock_df['Barcode'].astype(str).str.replace(r'\.0$', '', regex=True)

            def match_stock(row, stock_df):
                sales_id = str(row['รหัสสินค้า']).strip()
                sales_name = str(row['ชื่อสินค้า']).strip()
                m1 = stock_df[stock_df['รหัสสินค้า'] == sales_id]
                if not m1.empty: return m1.iloc[0]
                m2 = stock_df[stock_df['Barcode'] == sales_id]
                if not m2.empty: return m2.iloc[0]
                m3 = stock_df[stock_df['ชื่อสินค้า'] == sales_name]
                if not m3.empty: return m3.iloc[0]
                return None

            def get_pack_multiplier(name):
                name = str(name).lower()
                matches = re.findall(r'x\s*(\d+)', name)
                matches += re.findall(r'\((\d+)\s*(?:ซอง|กระป๋อง|ชิ้น|ถุง|ขวด|p)\)', name)
                matches += re.findall(r'(\d+)\s*(?:ซอง|กระป๋อง|ชิ้น|ถุง|ขวด|p)', name)
                for m in matches:
                    if int(m) >= 12: return int(m)
                return 1

            matched_records, unmatched_records = [], []
            for _, row in sales_df.iterrows():
                match = match_stock(row, stock_df)
                base_record = {
                    'รหัสสินค้าในระบบ (ยึดสต็อกเป็นหลัก)': match['รหัสสินค้า'] if match is not None else row['รหัสสินค้า'],
                    'ชื่อสินค้า (สต็อก)': match['ชื่อสินค้า'] if match is not None else row['ชื่อสินค้า'],
                    'หมวดหมู่ (ยอดขาย)': row['หมวดหมู่'],
                    'จำนวนพร้อมขาย (สต็อก)': match['จำนวนพร้อมขาย'] if match is not None else 0,
                    'ยอดขาย (คอลัมน์ จำนวน จากยอดขาย)': row['จำนวน'],
                    'ราคา/หน่วย (ยอดขาย)': row['ราคา/หน่วย'],
                    'รายการต้นทุน (ยอดขาย)': row['ต้นทุน'],
                    'Sales_Name_Original': row['ชื่อสินค้า']
                }
                if match is not None: matched_records.append(base_record)
                else: unmatched_records.append(base_record)

            df_matched = pd.DataFrame(matched_records)
            df_unmatched = pd.DataFrame(unmatched_records)

            final_records, cut_records = [], []
            if not df_matched.empty:
                for _, row in df_matched.iterrows():
                    is_pack = get_pack_multiplier(row['Sales_Name_Original']) >= 12
                    stock_qty = pd.to_numeric(row['จำนวนพร้อมขาย (สต็อก)'], errors='coerce')
                    stock_qty = 0 if pd.isna(stock_qty) else stock_qty
                    sales_qty = pd.to_numeric(row['ยอดขาย (คอลัมน์ จำนวน จากยอดขาย)'], errors='coerce')
                    sales_qty = 0 if pd.isna(sales_qty) else sales_qty
                    
                    out_row = row.copy()
                    if is_pack:
                        out_row['Is_Pack'] = True
                        final_records.append(out_row)
                    else:
                        if stock_qty >= sales_qty:
                            out_row['Is_Pack'] = False
                            final_records.append(out_row)
                        elif 0 < stock_qty < sales_qty:
                            out_row['ยอดขาย (คอลัมน์ จำนวน จากยอดขาย)'] = stock_qty
                            out_row['Is_Pack'] = False
                            final_records.append(out_row)
                        else:
                            cut_records.append(out_row)

            df_final = pd.DataFrame(final_records)
            df_cut = pd.DataFrame(cut_records)
            columns_part1 = ['รหัสสินค้าในระบบ (ยึดสต็อกเป็นหลัก)', 'ชื่อสินค้า (สต็อก)', 'หมวดหมู่ (ยอดขาย)', 'จำนวนพร้อมขาย (สต็อก)', 'ยอดขาย (คอลัมน์ จำนวน จากยอดขาย)', 'ราคา/หน่วย (ยอดขาย)', 'รายการต้นทุน (ยอดขาย)']

            buffer_comp = io.BytesIO()
            with pd.ExcelWriter(buffer_comp, engine='xlsxwriter') as writer:
                if not df_matched.empty: df_matched[columns_part1].to_excel(writer, sheet_name='Sheet1', index=False)
                if not df_unmatched.empty: df_unmatched[columns_part1].to_excel(writer, sheet_name='Sheet2', index=False)
                if not df_final.empty: df_final[columns_part1].to_excel(writer, sheet_name='Sheet_Final', index=False)
                if not df_cut.empty: df_cut[columns_part1].to_excel(writer, sheet_name='Sheet_Cut', index=False)
            
            # ---------------- ส่วนที่ 2 สร้างบิลขาย ----------------
            top_header = ['รายการขาย', '', '', '', '', '', '', '', '', '', '', '', '', '', '', '', '', 'ตัวแทนจำหน่าย', '', '', '', 'ช่องทางจัดส่ง', '', '', '', '', '', '', '', '', '', 'สถานะ', '', '', 'ข้อมูลการชำระเงิน', '', '', 'ข้อมูลสินค้า', '', '', '', '']
            sub_header = ['หมายเลขรายการ', 'รหัสลูกค้า', 'ชื่อลูกค้า', 'อีเมลลูกค้า', 'เบอร์โทรลูกค้า', 'ที่อยู่ลูกค้า', 'เลขประจำตัวผู้เสียภาษี', 'ชื่อสาขา', 'เลขที่สาขา', 'วันที่ทำรายการ', 'ช่องทางการขาย', 'ส่วนลดท้ายบิล', 'ประเภทภาษีมูลค่าเพิ่ม(ไม่มี,แยกภาษี,รวมภาษี)', 'ภาษีมูลค่าเพิ่ม', 'อ้างอิง', 'หมายเหตุ', 'Tag(ใช้ "," คั่นสำหรับหลาย Tag)', 'ชื่อตัวแทนจำหน่าย', 'อีเมลตัวแทนจำหน่าย', 'เบอร์โทรตัวแทนจำหน่าย', 'ที่อยู่ตัวแทนจำหน่าย', 'วันที่จัดส่ง', 'ช่องทางจัดส่ง', 'ค่าส่ง', 'เก็บเงินปลายทาง (ไม่มี,มี)', 'ภาษีค่าส่ง (ไม่มี,มี)', 'ชื่อผู้รับ', 'เบอร์โทรผู้รับ', 'อีเมลผู้รับ', 'ที่อยู่จัดส่ง', 'Tracking No', 'สถานะ(รอ,สำเร็จ)', 'รหัสคลัง/สาขา', 'ชื่อคลัง/สาขา', 'ช่องทางการชำระเงิน', 'จำนวนเงินที่ชำระ', 'วันที่ชำระ', 'รหัสสินค้า', 'ชื่อสินค้า', 'จำนวน', 'ราคาต่อหน่วย', 'ส่วนลดต่อหน่วย']

            export_rows = [top_header, sub_header]
            stock_names = stock_df['ชื่อสินค้า'].dropna().tolist()
            single_stock_names = [name for name in stock_names if get_pack_multiplier(name) < 12]

            if not df_final.empty:
                idx_no, idx_cus_id, idx_cus_name, idx_sale_ch = sub_header.index('หมายเลขรายการ'), sub_header.index('รหัสลูกค้า'), sub_header.index('ชื่อลูกค้า'), sub_header.index('ช่องทางการขาย')
                idx_status, idx_wh_code, idx_wh_name = sub_header.index('สถานะ(รอ,สำเร็จ)'), sub_header.index('รหัสคลัง/สาขา'), sub_header.index('ชื่อคลัง/สาขา')
                idx_item_code, idx_item_name, idx_qty, idx_price = sub_header.index('รหัสสินค้า'), sub_header.index('ชื่อสินค้า'), sub_header.index('จำนวน'), sub_header.index('ราคาต่อหน่วย')

                is_first_row = True # ใช้ตัวแปรเช็คบรรทัดแรกแทน Index

                for _, row in df_final.iterrows():
                    is_pack = row.get('Is_Pack', False)
                    item_code = row['รหัสสินค้าในระบบ (ยึดสต็อกเป็นหลัก)']
                    item_name = row['ชื่อสินค้า (สต็อก)']
                    final_qty = pd.to_numeric(row['ยอดขาย (คอลัมน์ จำนวน จากยอดขาย)'], errors='coerce')
                    final_qty = 0 if pd.isna(final_qty) else final_qty
                    
                    if is_pack:
                        search_name = re.sub(r'x\s*\d+', '', item_name, flags=re.IGNORECASE)
                        search_name = re.sub(r'\(\d+\s*(?:ซอง|กระป๋อง|ชิ้น|ถุง|ขวด|p)\)', '', search_name, flags=re.IGNORECASE).strip()
                        matches = get_close_matches(search_name, single_stock_names, n=1, cutoff=0.6)
                        if matches:
                            matched_stock_row = stock_df[stock_df['ชื่อสินค้า'] == matches[0]].iloc[0]
                            item_code = matched_stock_row['รหัสสินค้า']
                            item_name = matches[0]
                            
                    total_cost = pd.to_numeric(row['รายการต้นทุน (ยอดขาย)'], errors='coerce')
                    total_cost = 0 if pd.isna(total_cost) else total_cost
                    unit_price = total_cost / final_qty if final_qty > 0 else 0
                    
                    new_row = [''] * 42
                    
                    # ถ้าเป็นสินค้าตัวแรกที่ถูกเพิ่มลงไปในบิล ให้กรอก Header ข้อมูลลูกค้า
                    if is_first_row:
                        new_row[idx_no] = 'Auto'
                        new_row[idx_cus_id] = 'TWP001-S'
                        new_row[idx_cus_name] = 'ลูกค้าขายส่งอาหารสัตว์เลี้ยง'
                        new_row[idx_sale_ch] = 'หน้าร้าน'
                        new_row[idx_status] = 'รอ'
                        new_row[idx_wh_code] = 'W0002'
                        new_row[idx_wh_name] = 'TWINPETSHOP'
                        is_first_row = False # ปิดสวิตช์ เพื่อให้บรรทัดต่อไปว่างเปล่า
                        
                    new_row[idx_item_code] = item_code
                    new_row[idx_item_name] = item_name
                    new_row[idx_qty] = final_qty
                    new_row[idx_price] = unit_price
                    
                    export_rows.append(new_row)

            buffer_order = io.BytesIO()
            df_export = pd.DataFrame(export_rows)
            df_export.to_excel(buffer_order, index=False, header=False, engine='xlsxwriter')

            st.success('✅ ประมวลผลสำเร็จเรียบร้อยแล้ว!')
            
            col_dl1, col_dl2 = st.columns(2)
            with col_dl1:
                st.download_button(
                    label="⬇️ โหลดไฟล์เปรียบเทียบสต็อก",
                    data=buffer_comp.getvalue(),
                    file_name="Stock_Sales_Comparison_Output.xlsx",
                    mime="application/vnd.ms-excel",
                    use_container_width=True
                )
            with col_dl2:
                st.download_button(
                    label="⬇️ โหลดไฟล์นำเข้าบิลขาย (SilomPOS)",
                    data=buffer_order.getvalue(),
                    file_name="Final_Sell_Order.xlsx",
                    mime="application/vnd.ms-excel",
                    type="primary",
                    use_container_width=True
                )
