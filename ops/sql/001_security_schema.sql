USE [HSGPonto];
GO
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
