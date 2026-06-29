import os
import re
import subprocess
import tempfile
import time
from datetime import date
import sys
import json
import paho.mqtt.client as mqtt
from fpdf import FPDF

def _fmt_num(val):
    try:
        f = float(val)
        return str(int(f)) if f == int(f) else str(f)
    except (ValueError, TypeError):
        return str(val).strip()

def parse_any_file(filepath):
    with open(filepath, 'r', errors='ignore') as f:
        content = f.read()
    data = {
        'Filename': os.path.basename(filepath),
        'Prog_Name': '', 'Tool_Type': '',
        'Dia': '', 'Allowance': '',
        'Time': '', 'RPM': '', 'Feed': '',
    }
    stem = os.path.splitext(data['Filename'])[0]
    m = re.search(r'(?:PROGRAM NAME|Toolpath Name)\s*:\s*([^)\n]+)', content, re.I)
    data['Prog_Name'] = m.group(1).strip() if m else stem
    m = (re.search(r'TOOL TYPE\s*:\s*([A-Za-z]+)', content, re.I)
          or re.search(r'\(\s*Tool:\s*([A-Za-z]+)', content, re.I))
    if m: data['Tool_Type'] = m.group(1).strip().upper()
    m = (re.search(r'\(\s*\d+\s*\|[^|]+\|\s*([\d.]+)', content)
          or re.search(r'TOOL DIA\s*:\s*([\d.]+)', content, re.I)
          or re.search(r'DIAMETER\s*:\s*([\d.]+)', content, re.I)
          or re.search(r'TOOLDIA\.(\d+\.?\d*)', content, re.I))
    if m: data['Dia'] = _fmt_num(m.group(1))
    else:
        m = (re.search(r'(?:BALL|BULL|BOLL)[-_ ]?(\d+(?:\.\d+)?)', stem, re.I)
              or re.search(r'(\d+(?:\.\d+)?)\s*[-_ ]?(?:BALL|BULL|BOLL)', stem, re.I)
              or re.search(r'D(\d+(?:\.\d+)?)', stem, re.I))
        if m: data['Dia'] = _fmt_num(m.group(1))
    if not data['Tool_Type']:
        m = re.search(r'(BNC|ENDM|BALL|BULL|BOLL)', stem, re.I)
        if m:
            tt = m.group(1).upper()
            if tt == 'BNC': data['Tool_Type'] = 'BULL'
            elif tt == 'ENDM': data['Tool_Type'] = 'END'
            else: data['Tool_Type'] = tt
    m = re.search(r'THICKNESS\s*:\s*(-?[\d.]+)', content, re.I)
    if m: data['Allowance'] = m.group(1).strip()
    m = re.search(r'DURATION\s*:\s*(\d+)\s*HOURS?\s*(\d+)\s*MIN\S*\s*(\d+)\s*SEC', content, re.I)
    if not m: m = re.search(r'\bTIME\s*:\s*(\d+)\s*/\s*(\d+)\s*/\s*(\d+)', content, re.I)
    if m:
        h, mi, s = (int(g) for g in m.groups())
        data['Time'] = '%d:%02d:%02d' % (h, mi, s)
    rpms = re.findall(r'\bS(\d{3,6})\b', content)
    if rpms: data['RPM'] = max(rpms, key=int)
    feeds = re.findall(r'\bF(\d+(?:\.\d+)?)', content)
    if feeds: data['Feed'] = _fmt_num(max(feeds, key=float))
    return data

def tool_label(d):
    fn = d['Filename'].upper()
    tt = d['Tool_Type']
    if 'BALL' in tt: name = 'Ball'
    elif 'TIPRADIUS' in tt or 'BULL' in tt: name = 'Bull'
    elif 'END' in tt: name = 'Endmill'
    elif 'BULL' in fn: name = 'Bull'
    elif 'BALL' in fn or 'BOLL' in fn: name = 'Ball'
    elif 'END' in fn: name = 'Endmill'
    else: name = ''
    if d['Dia'] and name: return d['Dia'] + name
    return name or ''

def build_jobcard_pdf(parsed, mc_id='', mc_name='', output_path='jobcard.pdf', folder_name=''):
    today = date.today().strftime('%d-%m-%Y')
    chunk_size = 20
    chunks = [parsed[i:i+chunk_size] for i in range(0, len(parsed), chunk_size)]

    pdf = FPDF(orientation='L', unit='mm', format='A4')
    pdf.set_auto_page_break(auto=False)
    pdf.set_margins(8, 6, 8)

    usable_w = 297 - 16
    usable_h = 210 - 12

    col_widths = [11, 24, 62, 20, 20, 22, 22, 22, 22, 35]
    total_cw = sum(col_widths)
    col_widths = [w * usable_w / total_cw for w in col_widths]

    info_h = 4 * 5.5
    title_h = 15
    header_h = 7
    footer_h = 20
    gap = 3
    data_area_h = usable_h - info_h - title_h - header_h - footer_h - gap
    row_h = data_area_h / chunk_size

    for page_idx, chunk in enumerate(chunks):
        pdf.add_page()
        start_num = page_idx * chunk_size + 1

        pdf.set_font('Helvetica', 'B', 15)
        pdf.cell(0, 8, 'ASK AUTOMOTIVE PVT. LTD', align='C', new_x='LMARGIN', new_y='NEXT')
        pdf.set_font('Helvetica', 'B', 11)
        pdf.cell(0, 6, 'VMC JOB FORMAT', align='C', new_x='LMARGIN', new_y='NEXT')
        pdf.ln(1)

        row_w = usable_w / 3
        pdf.set_font('Helvetica', '', 8)
        pdf.cell(row_w, 6, 'TOOL No :-', border=1)
        pdf.cell(row_w, 6, 'DETAIL NO :-', border=1)
        pdf.cell(row_w, 6, 'OPERATOR :-', border=1, new_x='LMARGIN', new_y='NEXT')
        pdf.cell(row_w, 6, 'TOOL NAME :-', border=1)
        pdf.cell(row_w, 6, 'CAM ENGINEER :-', border=1)
        pdf.cell(row_w, 6, 'MACHINE :- ' + mc_name, border=1, new_x='LMARGIN', new_y='NEXT')
        pdf.cell(row_w, 6, 'DETAIL No :-', border=1)
        pdf.cell(row_w, 6, 'DATE :- ' + today, border=1)
        pdf.cell(row_w, 6, 'DATE :- ' + today, border=1, new_x='LMARGIN', new_y='NEXT')
        pdf.cell(row_w, 6, 'NC FILE LOCATION :- ' + folder_name, border=1)
        pdf.cell(row_w * 2, 6, 'D\\NC PROGRAMS:-', border=1, new_x='LMARGIN', new_y='NEXT')
        pdf.ln(1)

        pdf.set_font('Helvetica', 'B', 7)
        cw = col_widths
        headers = ['S.No.', 'TOOL', 'PROGRAM DESCRIPTION', 'ALLOW.', 'TOOL O/H', 'EST. TIME', 'START TIME', 'FINISH TIME', 'ACTUAL TIME', 'REMARKS']
        # Row 1: S.No.(rowspan=2) | PROGRAM DETAILS(colspan=2) | ALLOW.(rowspan=2) | ... | REMARKS(rowspan=2)
        pdf.cell(cw[0], header_h, 'S.No.', border=1, align='C')
        pdf.cell(cw[1]+cw[2], header_h, 'PROGRAM DETAILS', border=1, align='C')
        for i in range(3, 10):
            pdf.cell(cw[i], header_h, headers[i], border=1, align='C')
        pdf.ln()
        # Row 2: TOOL | PROGRAM DESCRIPTION
        pdf.cell(cw[0], header_h, '', border=1, align='C')
        pdf.cell(cw[1], header_h, 'TOOL', border=1, align='C')
        pdf.cell(cw[2], header_h, 'PROGRAM DESCRIPTION', border=1, align='C')
        for i in range(3, 10):
            pdf.cell(cw[i], header_h, '', border=1, align='C')
        pdf.ln()

        pdf.set_font('Helvetica', '', 7)
        for j in range(chunk_size):
            sno = start_num + j
            pdf.cell(col_widths[0], row_h, str(sno), border=1, align='C')
            if j < len(chunk):
                d = chunk[j]
                vals = [tool_label(d), d.get('Prog_Name', ''), d.get('Allowance', ''), '', d.get('Time', ''), '', '', '', '']
                for i, v in enumerate(vals):
                    pdf.cell(col_widths[i+1], row_h, str(v), border=1)
            else:
                for i in range(1, 10):
                    pdf.cell(col_widths[i], row_h, '', border=1)
            pdf.ln()

        cw = col_widths
        fh = 6
        pdf.set_font('Helvetica', 'B', 7)
        # Row 1: MACHINE CONDITIONS (3) | JOB SETTING TIME (4) | TOTAL TIME TAKEN (3)
        pdf.cell(cw[0]+cw[1]+cw[2], fh, 'MACHINE CONDITIONS', border=1, align='C')
        pdf.cell(cw[3]+cw[4]+cw[5]+cw[6], fh, 'JOB SETTING TIME', border=1, align='C')
        pdf.cell(cw[7]+cw[8]+cw[9], fh, 'TOTAL TIME TAKEN :-', border=1, align='C', new_x='LMARGIN', new_y='NEXT')
        # Row 2: X | Y | HEIGHT OFFSET | EST TIME(2) | ACT TIME(2) | CHECKED BY(3, rowspan=2)
        pdf.set_font('Helvetica', '', 7)
        pdf.cell(cw[0], fh, 'X:', border=1)
        pdf.cell(cw[1], fh, 'Y:', border=1)
        pdf.cell(cw[2], fh, 'HEIGHT OFFSET', border=1, align='C')
        pdf.cell(cw[3]+cw[4], fh, 'ESTIMATED TIME', border=1, align='C')
        pdf.cell(cw[5]+cw[6], fh, 'ACTUAL TIME', border=1, align='C')
        # Draw CHECKED BY (rowspan=2, rightmost 3 cols)
        checked_x = pdf.get_x()
        checked_y = pdf.get_y()
        checked_w = cw[7]+cw[8]+cw[9]
        pdf.cell(checked_w, fh*2, '', border=1)
        pdf.set_xy(checked_x + 1, checked_y + 1)
        pdf.set_font('Helvetica', '', 7)
        pdf.cell(checked_w, fh, 'CHECKED BY:-', align='L')
        pdf.set_xy(pdf.l_margin, checked_y + fh*2)
        # Row 3: draw empty cells cols 0-6 alongside bottom half of CHECKED BY
        pdf.set_y(pdf.get_y() - fh)
        pdf.cell(cw[0], fh, '', border=1)
        pdf.cell(cw[1], fh, '', border=1)
        pdf.cell(cw[2], fh, '', border=1)
        pdf.cell(cw[3]+cw[4], fh, '', border=1)
        pdf.cell(cw[5]+cw[6], fh, '', border=1, new_x='LMARGIN', new_y='NEXT')

    pdf.output(output_path)
    print('Job card generated: ' + output_path)

MQTT_BROKER = '192.168.90.91'
MQTT_PORT = 1883
MQTT_MC_ID = 'maching'

LOCAL_BASE_PATH = '/home/pc_share'

def resolve_folder_path(fm_path):
    fm_path = fm_path.strip().strip('/')
    if os.path.isabs(fm_path):
        return fm_path
    return os.path.join(LOCAL_BASE_PATH, fm_path)

def publish_status(client, mc_id, status, reason, file_path='', no_of_programs=0):
    resp = json.dumps({'mc_id': mc_id, 'status': status, 'reason': reason, 'file_path': file_path, 'no_of_programs': no_of_programs})
    response_topic = 'hytech/machine/' + mc_id + '/jobcard/status'
    client.publish(response_topic, resp)
    print('MQTT published to %s: %s' % (response_topic, resp))

def on_connect(client, userdata, flags, rc, properties=None):
    if rc == 0:
        mc_id = client._mc_id
        topic = 'hytech/machine/' + mc_id + '/jobcard/request'
        print('Connected to MQTT broker: ' + client._broker_host + ':' + str(client._broker_port))
        client.subscribe(topic)
        print('Subscribed to topic: ' + topic)
    else:
        print('Connection failed, rc=' + str(rc))

def on_message(client, userdata, msg):
    mc_id = msg.topic.split('/')[2]
    try:
        payload = json.loads(msg.payload.decode('utf-8'))
        mc_name = payload.get('mc_name', '')
        folder_path = payload.get('folder_path', '')
        if not folder_path:
            file_path = 'UNKNOWN'
            folder_path = LOCAL_BASE_PATH
        else:
            file_path = folder_path
            folder_path = resolve_folder_path(folder_path)
        print('MQTT received: mc_id=%s, mc_name=%s, folder_path=%s' % (mc_id, mc_name, folder_path))
        result = generate_jobcard(folder_path, mc_id, mc_name, file_path)
        if result['status'] == 'OK':
            publish_status(client, mc_id, 'OK', 'PDF generated successfully', file_path, result['no_of_programs'])
        else:
            publish_status(client, mc_id, 'FAIL', result['reason'], file_path, result['no_of_programs'])
    except Exception as e:
        print('Error parsing MQTT message: ' + str(e))
        publish_status(client, mc_id, 'FAIL', str(e), 'UNKNOWN', 0)

def generate_jobcard(folder_path, mc_id='', mc_name='', display_name=''):
    folder_path = os.path.abspath(folder_path)
    folder_name = display_name or os.path.basename(folder_path) or 'UNKNOWN'
    if not os.path.isdir(folder_path):
        print('Invalid folder: ' + folder_path)
        return {'status': 'FAIL', 'reason': 'Invalid folder path: ' + folder_path, 'no_of_programs': 0}
    os.chdir(folder_path)
    files = sorted([f for f in os.listdir('.') if os.path.isfile(f) and not f.lower().endswith(('.jpg', '.jpeg', '.png', '.bmp', '.pdf'))])
    no_of_programs = len(files)
    if not files:
        print('No files found in: ' + folder_path)
        return {'status': 'FAIL', 'reason': 'No NC files found in: ' + folder_path, 'no_of_programs': 0}
    parsed = [parse_any_file(f) for f in files]
    output_pdf = os.path.join(folder_path, 'jobcard_output.pdf')
    try:
        build_jobcard_pdf(parsed, mc_id, mc_name, output_pdf, folder_name)
    except Exception as e:
        print('PDF generation error: ' + str(e))
        return {'status': 'FAIL', 'reason': 'PDF generation error: ' + str(e), 'no_of_programs': no_of_programs}
    for d in parsed:
        print('  parsed: %-20s tool=%-10s dia=%-5s time=%-8s' % (
            d['Filename'], tool_label(d), d['Dia'], d['Time']))
    return {'status': 'OK', 'reason': '', 'no_of_programs': no_of_programs}

def main():
    if '--mqtt' in sys.argv:
        mqtt_idx = sys.argv.index('--mqtt')
        broker = sys.argv[mqtt_idx + 1] if mqtt_idx + 1 < len(sys.argv) and not sys.argv[mqtt_idx + 1].startswith('-') else MQTT_BROKER
        port = int(sys.argv[mqtt_idx + 2]) if mqtt_idx + 2 < len(sys.argv) and sys.argv[mqtt_idx + 2].isdigit() else MQTT_PORT
        mc_id = MQTT_MC_ID
        if '--mc_id' in sys.argv:
            mc_id_idx = sys.argv.index('--mc_id')
            mc_id = sys.argv[mc_id_idx + 1] if mc_id_idx + 1 < len(sys.argv) else MQTT_MC_ID
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        client._mc_id = mc_id
        client._broker_host = broker
        client._broker_port = port
        client.on_connect = on_connect
        client.on_message = on_message
        client.user_data_set(client)
        topic = 'hytech/machine/' + mc_id + '/jobcard/request'
        print('Connecting to MQTT broker ' + broker + ':' + str(port) + '...')
        print('Machine ID: ' + mc_id)
        print('Topic: ' + topic)
        client.connect(broker, port, 60)
        client.loop_forever()
    else:
        script_dir = os.path.dirname(os.path.abspath(__file__))
        generate_jobcard(script_dir)

if __name__ == '__main__':
    main()
