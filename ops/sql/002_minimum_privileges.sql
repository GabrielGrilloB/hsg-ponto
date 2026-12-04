-- Executar no SQL Server como administrador da instalação.
-- A aplicação usa autenticação Windows; não existe senha SQL no código.
USE [master];
GO
IF NOT EXISTS(SELECT 1 FROM sys.server_principals WHERE name=N'NT SERVICE\HSGPonto')
    CREATE LOGIN [NT SERVICE\HSGPonto] FROM WINDOWS;
IF IS_SRVROLEMEMBER(N'sysadmin',N'NT SERVICE\HSGPonto')=1
    ALTER SERVER ROLE sysadmin DROP MEMBER [NT SERVICE\HSGPonto];
GO
USE [HSGPonto];
GO
IF NOT EXISTS(SELECT 1 FROM sys.database_principals WHERE name=N'NT SERVICE\HSGPonto')
    CREATE USER [NT SERVICE\HSGPonto] FOR LOGIN [NT SERVICE\HSGPonto];
IF NOT EXISTS(SELECT 1 FROM sys.database_principals WHERE name=N'hsg_web')
    CREATE ROLE hsg_web;
IF IS_ROLEMEMBER(N'db_owner',N'NT SERVICE\HSGPonto')=1
    ALTER ROLE db_owner DROP MEMBER [NT SERVICE\HSGPonto];
IF IS_ROLEMEMBER(N'db_datareader',N'NT SERVICE\HSGPonto')=1
    ALTER ROLE db_datareader DROP MEMBER [NT SERVICE\HSGPonto];
IF IS_ROLEMEMBER(N'db_datawriter',N'NT SERVICE\HSGPonto')=1
    ALTER ROLE db_datawriter DROP MEMBER [NT SERVICE\HSGPonto];
IF IS_ROLEMEMBER(N'db_ddladmin',N'NT SERVICE\HSGPonto')=1
    ALTER ROLE db_ddladmin DROP MEMBER [NT SERVICE\HSGPonto];
IF IS_ROLEMEMBER(N'db_securityadmin',N'NT SERVICE\HSGPonto')=1
    ALTER ROLE db_securityadmin DROP MEMBER [NT SERVICE\HSGPonto];
IF IS_ROLEMEMBER(N'hsg_web',N'NT SERVICE\HSGPonto')<>1
    ALTER ROLE hsg_web ADD MEMBER [NT SERVICE\HSGPonto];
GRANT CONNECT TO [NT SERVICE\HSGPonto];
GRANT SELECT ON dbo.SchemaVersion TO hsg_web;
GRANT SELECT ON dbo.Sectors TO hsg_web;
GRANT SELECT ON dbo.Reasons TO hsg_web;
GRANT SELECT,INSERT ON dbo.Employees TO hsg_web;
GRANT SELECT,INSERT,UPDATE ON dbo.Users TO hsg_web;
GRANT SELECT,INSERT,UPDATE ON dbo.Records TO hsg_web;
GRANT SELECT,INSERT,DELETE ON dbo.RecordReasons TO hsg_web;
GRANT SELECT ON dbo.Imports TO hsg_web;
GRANT SELECT ON dbo.SourceRows TO hsg_web;
GRANT SELECT,INSERT ON dbo.Audit TO hsg_web;
GRANT SELECT,INSERT,UPDATE,DELETE ON dbo.AccessSessions TO hsg_web;
GRANT SELECT,INSERT,UPDATE,DELETE ON dbo.AuthThrottle TO hsg_web;
-- Logs de negócio são anexados, nunca apagados ou alterados pela aplicação.
DENY UPDATE,DELETE ON dbo.Audit TO hsg_web;
DENY DELETE ON dbo.Records TO hsg_web;
DENY DELETE ON dbo.Users TO hsg_web;
REVOKE SELECT,INSERT,DELETE ON dbo.LoginAttempts FROM hsg_web;
GO
-- A identidade abaixo deve resultar em sysadmin=0, db_owner=0 e ddl=0.
EXECUTE AS LOGIN=N'NT SERVICE\HSGPonto';
SELECT SUSER_SNAME() AS identidade,
       IS_SRVROLEMEMBER('sysadmin') AS sysadmin,
       IS_MEMBER('db_owner') AS db_owner,
       HAS_PERMS_BY_NAME(DB_NAME(),'DATABASE','ALTER') AS ddl;
REVERT;
GO
