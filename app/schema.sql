SET XACT_ABORT ON;
IF OBJECT_ID(N'dbo.SchemaVersion', N'U') IS NULL
BEGIN
CREATE TABLE dbo.SchemaVersion(version int NOT NULL PRIMARY KEY, applied_at datetime2 NOT NULL DEFAULT SYSUTCDATETIME());
CREATE TABLE dbo.Sectors(id int IDENTITY PRIMARY KEY, name nvarchar(150) NOT NULL UNIQUE, active bit NOT NULL DEFAULT 1);
CREATE TABLE dbo.Employees(id int IDENTITY PRIMARY KEY, name nvarchar(300) NOT NULL, name_key nvarchar(300) COLLATE Latin1_General_100_BIN2 NOT NULL UNIQUE, active bit NOT NULL DEFAULT 1);
CREATE TABLE dbo.Reasons(code varchar(30) PRIMARY KEY, label nvarchar(100) NOT NULL, sort_order int NOT NULL);
INSERT dbo.Reasons VALUES ('falta',N'Falta',1),('banco_horas',N'Banco de horas',2),('atestado',N'Atestado',3),('saida_antecipada',N'Saída antecipada',4),('troca_folga',N'Troca de folga',5),('outro',N'Outro motivo',6);
CREATE TABLE dbo.Users(
 id int IDENTITY PRIMARY KEY, username nvarchar(100) NOT NULL UNIQUE, display_name nvarchar(150) NOT NULL,
 password_hash varchar(300) NOT NULL, role varchar(20) NOT NULL CHECK(role IN ('admin','editor','reader')),
 active bit NOT NULL DEFAULT 1, must_change bit NOT NULL DEFAULT 0, session_version int NOT NULL DEFAULT 1,
 created_at datetime2 NOT NULL DEFAULT SYSUTCDATETIME());
CREATE TABLE dbo.Imports(
 id int IDENTITY PRIMARY KEY, sha256 char(64) NOT NULL UNIQUE, filename nvarchar(300) NOT NULL,
 source_path nvarchar(1000) NOT NULL, archive_path nvarchar(1000) NOT NULL,
 report_json nvarchar(max) NOT NULL, imported_at datetime2 NOT NULL DEFAULT SYSUTCDATETIME());
CREATE TABLE dbo.SourceRows(
 id bigint IDENTITY PRIMARY KEY, import_id int NOT NULL REFERENCES dbo.Imports(id), sheet_name nvarchar(150) NOT NULL,
 row_number int NOT NULL, row_kind varchar(30) NOT NULL, raw_json nvarchar(max) NOT NULL,
 CONSTRAINT UQ_SourceRow UNIQUE(import_id,sheet_name,row_number));
CREATE TABLE dbo.Records(
 id bigint IDENTITY PRIMARY KEY, event_date date NULL, sector_id int NOT NULL REFERENCES dbo.Sectors(id),
 employee_id int NULL REFERENCES dbo.Employees(id), employee_name nvarchar(300) NULL,
 observation nvarchar(max) NOT NULL CHECK(LEN(LTRIM(RTRIM(observation)))>0), supervisor nvarchar(300) NULL, reason_original nvarchar(max) NULL,
 source_row_id bigint NULL REFERENCES dbo.SourceRows(id), review_flags nvarchar(max) NOT NULL DEFAULT N'[]',
 status varchar(20) NOT NULL CONSTRAINT CK_Records_Status CHECK(status IN ('registered','review','reviewed','cancelled')) DEFAULT 'registered',
 cancellation_note nvarchar(1000) NULL, review_note nvarchar(2000) NULL,
 created_by int NULL REFERENCES dbo.Users(id), updated_by int NULL REFERENCES dbo.Users(id),
 created_at datetime2 NOT NULL DEFAULT SYSUTCDATETIME(), updated_at datetime2 NOT NULL DEFAULT SYSUTCDATETIME(),
 version int NOT NULL DEFAULT 1);
CREATE UNIQUE INDEX UX_Records_Source ON dbo.Records(source_row_id) WHERE source_row_id IS NOT NULL;
CREATE INDEX IX_Records_DateSector ON dbo.Records(event_date DESC,sector_id) INCLUDE(employee_name,status);
CREATE INDEX IX_Records_Status ON dbo.Records(status,event_date DESC);
CREATE TABLE dbo.RecordReasons(record_id bigint NOT NULL REFERENCES dbo.Records(id), reason_code varchar(30) NOT NULL REFERENCES dbo.Reasons(code), PRIMARY KEY(record_id,reason_code));
CREATE TABLE dbo.Audit(
 id bigint IDENTITY PRIMARY KEY, record_id bigint NULL REFERENCES dbo.Records(id), user_id int NULL REFERENCES dbo.Users(id),
 action varchar(50) NOT NULL, before_json nvarchar(max) NULL, after_json nvarchar(max) NULL,
 ip_address varchar(80) NULL, created_at datetime2 NOT NULL DEFAULT SYSUTCDATETIME());
CREATE INDEX IX_Audit_Record ON dbo.Audit(record_id,id DESC);
CREATE TABLE dbo.LoginAttempts(id bigint IDENTITY PRIMARY KEY, ip_address varchar(80) NOT NULL, username nvarchar(100) NOT NULL, attempted_at datetime2 NOT NULL DEFAULT SYSUTCDATETIME());
CREATE INDEX IX_LoginAttempts_Time ON dbo.LoginAttempts(ip_address,attempted_at);
INSERT dbo.SchemaVersion(version) VALUES(1),(2);
END;

IF NOT EXISTS(SELECT 1 FROM dbo.SchemaVersion WHERE version=2)
BEGIN
    DECLARE @status_constraint sysname;
    SELECT @status_constraint=name FROM sys.check_constraints
    WHERE parent_object_id=OBJECT_ID(N'dbo.Records')
      AND (parent_column_id=COLUMNPROPERTY(OBJECT_ID(N'dbo.Records'),N'status','ColumnId') OR name=N'CK_Records_Status');
    IF @status_constraint IS NOT NULL
    BEGIN
        DECLARE @drop_status_constraint nvarchar(500);
        SET @drop_status_constraint=N'ALTER TABLE dbo.Records DROP CONSTRAINT '+QUOTENAME(@status_constraint);
        EXEC(@drop_status_constraint);
    END;
    ALTER TABLE dbo.Records WITH CHECK ADD CONSTRAINT CK_Records_Status CHECK(status IN ('registered','review','reviewed','cancelled'));
    IF NOT EXISTS(SELECT 1 FROM dbo.Reasons WHERE code='troca_folga')
        INSERT dbo.Reasons(code,label,sort_order) VALUES('troca_folga',N'Troca de folga',5);
    UPDATE dbo.Reasons SET sort_order=6 WHERE code='outro';
    INSERT dbo.SchemaVersion(version) VALUES(2);
END;

IF NOT EXISTS(SELECT 1 FROM dbo.SchemaVersion WHERE version=3)
BEGIN
    CREATE TABLE dbo.AccessSessions(
        token_hash char(64) NOT NULL PRIMARY KEY,
        user_id int NOT NULL REFERENCES dbo.Users(id),
        session_version int NOT NULL,
        csrf varchar(64) NOT NULL,
        created_at datetime2 NOT NULL DEFAULT SYSUTCDATETIME(),
        expires_at datetime2 NOT NULL);
    CREATE INDEX IX_AccessSessions_Expiry ON dbo.AccessSessions(expires_at);
    INSERT dbo.SchemaVersion(version) VALUES(3);
END;

IF NOT EXISTS(SELECT 1 FROM dbo.SchemaVersion WHERE version=4)
BEGIN
    DECLARE @must_change_default sysname;
    SELECT @must_change_default=d.name
    FROM sys.default_constraints d JOIN sys.columns c
      ON c.object_id=d.parent_object_id AND c.column_id=d.parent_column_id
    WHERE d.parent_object_id=OBJECT_ID(N'dbo.Users') AND c.name=N'must_change';
    IF @must_change_default IS NOT NULL
    BEGIN
        DECLARE @drop_must_change_default nvarchar(500);
        SET @drop_must_change_default=N'ALTER TABLE dbo.Users DROP CONSTRAINT '+QUOTENAME(@must_change_default);
        EXEC(@drop_must_change_default);
    END;
    ALTER TABLE dbo.Users ADD CONSTRAINT DF_Users_MustChange DEFAULT 0 FOR must_change;
    UPDATE dbo.Users SET must_change=0 WHERE must_change=1;
    INSERT dbo.SchemaVersion(version) VALUES(4);
END;

IF NOT EXISTS(SELECT 1 FROM dbo.SchemaVersion WHERE version=5)
BEGIN
    ALTER TABLE dbo.Users ADD sector_id int NULL CONSTRAINT FK_Users_Sector REFERENCES dbo.Sectors(id);
    DECLARE @user_role_constraint sysname;
    SELECT @user_role_constraint=name FROM sys.check_constraints
    WHERE parent_object_id=OBJECT_ID(N'dbo.Users')
      AND parent_column_id=COLUMNPROPERTY(OBJECT_ID(N'dbo.Users'),N'role','ColumnId');
    IF @user_role_constraint IS NOT NULL
    BEGIN
        DECLARE @drop_user_role_constraint nvarchar(500);
        SET @drop_user_role_constraint=N'ALTER TABLE dbo.Users DROP CONSTRAINT '+QUOTENAME(@user_role_constraint);
        EXEC(@drop_user_role_constraint);
    END;
    UPDATE dbo.Users SET role='editor',active=0,session_version=session_version+1 WHERE role='reader';
    ALTER TABLE dbo.Users WITH CHECK ADD CONSTRAINT CK_Users_Role CHECK(role IN ('admin','editor'));
    EXEC(N'ALTER TABLE dbo.Users WITH CHECK ADD CONSTRAINT CK_Users_AdminSector CHECK(role<>''admin'' OR sector_id IS NULL)');
    INSERT dbo.SchemaVersion(version) VALUES(5);
END;

IF NOT EXISTS(SELECT 1 FROM dbo.SchemaVersion WHERE version=6)
BEGIN
    ALTER TABLE dbo.Users DROP CONSTRAINT CK_Users_Role;
    ALTER TABLE dbo.Users DROP CONSTRAINT CK_Users_AdminSector;
    ALTER TABLE dbo.Users WITH CHECK ADD CONSTRAINT CK_Users_Role CHECK(role IN ('admin','editor','reader'));
    UPDATE dbo.Users SET sector_id=NULL,session_version=session_version+1 WHERE role='reader' AND sector_id IS NOT NULL;
    ALTER TABLE dbo.Users WITH CHECK ADD CONSTRAINT CK_Users_GlobalSector CHECK(role='editor' OR sector_id IS NULL);
    INSERT dbo.SchemaVersion(version) VALUES(6);
END;
-- Executar no banco HSGPonto com uma identidade autorizada à migração.
-- Não alterar senhas em lote: o hash será migrado após cada login correto.
SET XACT_ABORT ON;
IF NOT EXISTS(SELECT 1 FROM dbo.SchemaVersion WHERE version=7)
BEGIN
    ALTER TABLE dbo.AccessSessions ADD last_seen_at datetime2 NOT NULL
        CONSTRAINT DF_AccessSessions_LastSeen DEFAULT SYSUTCDATETIME();
    CREATE INDEX IX_AccessSessions_Idle ON dbo.AccessSessions(last_seen_at);
    CREATE TABLE dbo.AuthThrottle(
        bucket_hash char(64) NOT NULL PRIMARY KEY,
        kind varchar(10) NOT NULL CHECK(kind IN ('ip','account')),
        failed_count int NOT NULL DEFAULT 0 CHECK(failed_count>=0),
        window_started_at datetime2 NOT NULL,
        locked_until datetime2 NULL,
        updated_at datetime2 NOT NULL);
    CREATE INDEX IX_AuthThrottle_Updated ON dbo.AuthThrottle(updated_at);
    ALTER TABLE dbo.Audit ADD
        username nvarchar(100) NULL,
        client_machine nvarchar(150) NULL,
        server_machine nvarchar(150) NULL,
        user_agent nvarchar(300) NULL,
        outcome varchar(20) NULL,
        request_id char(24) NULL;
    -- Obriga novo login durante a passagem de HTTP para HTTPS.
    DELETE dbo.AccessSessions;
    INSERT dbo.SchemaVersion(version) VALUES(7);
END;
