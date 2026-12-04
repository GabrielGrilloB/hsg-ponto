"""Preserva a origem e importa as ocorrências uma única vez."""
import argparse
import hashlib
import json
import os
import re
import shutil
import unicodedata
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path

import openpyxl

from db import connect, dump, employee_id, initialize
from security import validate_workbook

PHARMACY_SUPERVISOR = os.environ.get('HSG_PHARMACY_SUPERVISOR', '').strip()

REASONS = [('falta', 'FALTA'), ('banco_horas', 'BANCO DE HORAS'), ('atestado', 'ATESTADO'), ('saida_antecipada', 'SAIDA ANTECIPADA')]
MONTHS = {'JANEIRO','FEVEREIRO','MARCO','ABRIL','MAIO','JUNHO','JULHO','AGOSTO','SETEMBRO','OUTUBRO','NOVEMBRO','DEZEMBRO'}
PLACEHOLDERS = {'COLABORADOR', 'NOME', 'NOME DO COLABORADOR'}


def plain(value):
    return ''.join(c for c in unicodedata.normalize('NFKD', str(value or '').upper()) if not unicodedata.combining(c)).strip()


def text(value):
    return str(value).strip() if value is not None else ''


def parse_reasons(value):
    normalized = plain(value)
    selected = []
    for code, label in REASONS:
        match = re.search(re.escape(label) + r'\s*\(([^)]*)\)', normalized)
        if match and match.group(1).strip():
            selected.append(code)
    template = any(label in normalized for _, label in REASONS) and '(' in normalized
    if normalized and not template:
        selected.append('outro')
    return selected, template


def parse_date(value, today):
    flags = []
    parsed = None
    if isinstance(value, datetime):
        parsed = value.date()
    elif isinstance(value, date):
        parsed = value
    elif value is None or not text(value):
        flags.append('Data não preenchida')
    else:
        raw = text(value)
        match = re.fullmatch(r'(\d{1,2})/(\d{1,2})/(\d{2}|\d{4})', raw)
        if match:
            first, second, year = map(int, match.groups())
            year = year + 2000 if year < 100 else year
            if first > 12 and second <= 12:
                day, month = first, second
            elif second > 12 and first <= 12:
                month, day = first, second
            elif first == second:
                day, month = first, second
            else:
                flags.append('Data em texto ambígua: ' + raw)
                return None, flags
            try:
                parsed = date(year, month, day)
                flags.append('Data em texto convertida: ' + raw)
            except ValueError:
                flags.append('Data inválida: ' + raw)
        else:
            flags.append('Data fora do padrão: ' + raw)
    if parsed and parsed > today:
        flags.append('Data posterior à migração: ' + parsed.isoformat())
    return parsed, flags


def extract(source, today=None):
    today = today or date.today()
    validate_workbook(source)
    workbook = openpyxl.load_workbook(source, data_only=False)
    archived = []
    records = []
    sectors = []
    sheet_stats = []
    for sheet in workbook:
        sector = sheet.title.strip()
        sectors.append(sector)
        headers = {plain(cell.value): cell.column for cell in sheet[4] if cell.value is not None}
        required = {'DATA','COLABORADOR','MOTIVO','OBSERVACAO'}
        if not required.issubset(headers):
            raise ValueError('Cabeçalhos inesperados na aba ' + sheet.title)
        supervisor_col = headers.get('ENFERMEIRO') or headers.get('SUPERVISOR')
        if not supervisor_col:
            raise ValueError('Responsável não identificado na aba ' + sheet.title)
        count_before = len(records)
        kind_count = Counter()
        for row in sheet:
            populated = [cell for cell in row if cell.value is not None]
            if not populated:
                continue
            raw = {cell.coordinate: {'type':cell.data_type,'value':cell.value,'format':cell.number_format} for cell in populated}
            row_number = row[0].row
            values = lambda field: sheet.cell(row_number, headers[field]).value
            date_value = values('DATA')
            employee = text(values('COLABORADOR'))
            reason_text = text(values('MOTIVO'))
            observation = text(values('OBSERVACAO'))
            supervisor = text(sheet.cell(row_number, supervisor_col).value)
            reasons, is_template = parse_reasons(reason_text)
            kind = 'layout'
            record = None
            if row_number >= 5 and plain(date_value) == 'DATA' and plain(employee) == 'COLABORADOR':
                kind = 'header'
            elif row_number >= 5 and plain(date_value) in MONTHS and not any([employee,observation,supervisor,reasons]):
                kind = 'month_heading'
            elif row_number >= 5:
                substantive = any([text(date_value), employee, observation, supervisor, reasons]) or (reason_text and not is_template)
                if substantive:
                    kind = 'record'
                    event_date, flags = parse_date(date_value, today)
                    adjustments = []
                    if not observation:
                        adjustments.append('Observação vazia preenchida com o texto null conforme solicitação')
                    if plain(sector)=='FARMACIA' and not supervisor and PHARMACY_SUPERVISOR:
                        supervisor = PHARMACY_SUPERVISOR
                        adjustments.append('Responsável vazio da Farmácia preenchido conforme configuração privada')
                    if not employee:
                        flags.append('Colaborador não preenchido')
                    elif plain(employee) in PLACEHOLDERS:
                        flags.append('Nome do colaborador contém texto de modelo')
                    if not supervisor:
                        flags.append('Responsável não preenchido')
                    if not reasons:
                        flags.append('Motivo não marcado')
                    if len(reasons) > 1:
                        flags.append('Mais de um motivo marcado')
                    if 'outro' in reasons:
                        flags.append('Motivo em texto livre na origem')
                    record = {'source_sheet':sheet.title,'source_row':row_number,'sector':sector,'event_date':event_date,'employee_name':employee or None,'reasons':reasons,'reason_original':reason_text or None,'observation':observation or 'null','supervisor':supervisor or None,'review_flags':flags,'migration_adjustments':adjustments}
                    records.append(record)
                else:
                    kind = 'empty_template'
            archived.append({'sheet':sheet.title,'row':row_number,'kind':kind,'raw':raw})
            kind_count[kind] += 1
        sheet_stats.append({'sector':sector,'records':len(records)-count_before,'archived_rows':sum(kind_count.values()),'row_types':dict(kind_count)})
    duplicates = defaultdict(list)
    for item in records:
        key = dump([item[k] for k in ('sector','event_date','employee_name','reasons','observation','supervisor')])
        duplicates[key].append(item)
    duplicate_groups = 0
    for group in duplicates.values():
        if len(group) > 1:
            duplicate_groups += 1
            for item in group:
                item['review_flags'].append('Possível duplicidade na planilha; registro preservado')
    report = {'sheets':sheet_stats,'records':len(records),'archived_rows':len(archived),'review_records':sum(bool(item['review_flags']) for item in records),'duplicate_groups':duplicate_groups,'reason_counts':dict(Counter(code for item in records for code in item['reasons'])),'migration_date':today.isoformat(),'blank_observations_as_text_null':sum(item['observation']=='null' for item in records),'pharmacy_supervisors_filled':sum(any(adjustment.startswith('Responsável vazio da Farmácia preenchido') for adjustment in item['migration_adjustments']) for item in records)}
    return sectors, archived, records, report


def migrate(source, archive_dir, original_path, today=None):
    source = Path(source)
    validate_workbook(source)
    sha = hashlib.sha256(source.read_bytes()).hexdigest()
    sectors, archived, records, report = extract(source, today)
    initialize()
    archive_dir = Path(archive_dir)
    archive_dir.mkdir(parents=True, exist_ok=True)
    archive = archive_dir / (sha + '.xlsx')
    if not archive.exists():
        shutil.copy2(source, archive)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != sha:
        raise ValueError('A cópia arquivada não confere com a origem')
    with connect() as connection:
        existing = connection.execute('SELECT id FROM dbo.Imports WITH (UPDLOCK,HOLDLOCK) WHERE sha256=?', sha).fetchone()
        if existing:
            return {'already_imported':True,'import_id':existing[0],'sha256':sha,**report}
        import_id = connection.execute('INSERT dbo.Imports(sha256,filename,source_path,archive_path,report_json) OUTPUT INSERTED.id VALUES(?,?,?,?,?)',sha,Path(original_path).name,original_path,str(archive),dump(report)).fetchone()[0]
        sector_ids = {}
        for name in sectors:
            connection.execute('IF NOT EXISTS(SELECT 1 FROM dbo.Sectors WHERE name=?) INSERT dbo.Sectors(name) VALUES(?)',name,name)
            sector_ids[name] = connection.execute('SELECT id FROM dbo.Sectors WHERE name=?',name).fetchone()[0]
        source_ids = {}
        for row in archived:
            source_ids[(row['sheet'],row['row'])] = connection.execute('INSERT dbo.SourceRows(import_id,sheet_name,row_number,row_kind,raw_json) OUTPUT INSERTED.id VALUES(?,?,?,?,?)',import_id,row['sheet'],row['row'],row['kind'],dump(row['raw'])).fetchone()[0]
        for item in records:
            person_id = employee_id(connection,item['employee_name']) if plain(item['employee_name']) not in PLACEHOLDERS else None
            record_id = connection.execute('INSERT dbo.Records(event_date,sector_id,employee_id,employee_name,observation,supervisor,reason_original,source_row_id,review_flags,status) OUTPUT INSERTED.id VALUES(?,?,?,?,?,?,?,?,?,?)',item['event_date'],sector_ids[item['sector']],person_id,item['employee_name'],item['observation'],item['supervisor'],item['reason_original'],source_ids[(item['source_sheet'],item['source_row'])],dump(item['review_flags']),'review' if item['review_flags'] else 'registered').fetchone()[0]
            for code in item['reasons']:
                connection.execute('INSERT dbo.RecordReasons(record_id,reason_code) VALUES(?,?)',record_id,code)
            connection.execute('INSERT dbo.Audit(record_id,action,after_json) VALUES(?,?,?)',record_id,'import',dump(item))
        saved = connection.execute('SELECT COUNT(*) FROM dbo.Records r JOIN dbo.SourceRows s ON s.id=r.source_row_id WHERE s.import_id=?',import_id).fetchone()[0]
        saved_raw = connection.execute('SELECT COUNT(*) FROM dbo.SourceRows WHERE import_id=?',import_id).fetchone()[0]
        if saved != len(records) or saved_raw != len(archived):
            raise ValueError('A contagem do banco diverge da origem; migração revertida')
    return {'already_imported':False,'import_id':import_id,'sha256':sha,**report}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source')
    parser.add_argument('--archive-dir',default=r'C:\HSGPonto\data\sources')
    parser.add_argument('--original-path')
    parser.add_argument('--date')
    parser.add_argument('--inspect',action='store_true')
    args = parser.parse_args()
    day = date.fromisoformat(args.date) if args.date else None
    if args.inspect:
        print(dump(extract(args.source,day)[3]))
    else:
        print(dump(migrate(args.source,args.archive_dir,args.original_path or args.source,day)))
