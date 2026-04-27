/*
Run this script second in SSMS.
It creates all tables and inserts a default admin user.
*/

USE SasTechInvoices;
GO

-- Users (admin and workstation users)
IF OBJECT_ID(N'dbo.users', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.users
    (
        id INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
        username NVARCHAR(100) NOT NULL UNIQUE,
        password_hash NVARCHAR(255) NULL,
        password NVARCHAR(255) NULL,
        is_admin BIT NOT NULL CONSTRAINT DF_users_is_admin DEFAULT (0),
        computer_name NVARCHAR(150) NOT NULL,
        location NVARCHAR(200) NOT NULL,
        created_at DATETIME2(0) NOT NULL CONSTRAINT DF_users_created_at DEFAULT (SYSUTCDATETIME())
    );
END;
GO

-- Customers for recurring invoices
IF OBJECT_ID(N'dbo.customers', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.customers
    (
        id INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
        name NVARCHAR(200) NOT NULL,
        email NVARCHAR(200) NULL,
        phone NVARCHAR(50) NULL,
        address NVARCHAR(500) NULL,
        created_at DATETIME2(0) NOT NULL CONSTRAINT DF_customers_created_at DEFAULT (SYSUTCDATETIME())
    );
END;
GO

-- Invoices (main header)
IF OBJECT_ID(N'dbo.invoices', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.invoices
    (
        id INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
        invoice_number NVARCHAR(50) NOT NULL UNIQUE,
        customer_name NVARCHAR(200) NOT NULL,
        customer_email NVARCHAR(200) NULL,
        customer_address NVARCHAR(500) NULL,
        description NVARCHAR(MAX) NULL,
        invoice_type NVARCHAR(100) NOT NULL, -- websites/design/supplier/printing/custom
        subtotal_amount DECIMAL(18,2) NOT NULL CONSTRAINT DF_invoices_subtotal DEFAULT (0),
        tax_rate DECIMAL(9,2) NOT NULL CONSTRAINT DF_invoices_tax_rate DEFAULT (0),
        tax_amount DECIMAL(18,2) NOT NULL CONSTRAINT DF_invoices_tax_amount DEFAULT (0),
        total_amount DECIMAL(18,2) NOT NULL,
        created_by NVARCHAR(100) NOT NULL,
        computer_name NVARCHAR(150) NOT NULL,
        location NVARCHAR(200) NOT NULL,
        login_time DATETIME2(0) NULL,
        created_at DATETIME2(0) NOT NULL CONSTRAINT DF_invoices_created_at DEFAULT (SYSUTCDATETIME())
    );
END;
GO

-- Invoice line items
IF OBJECT_ID(N'dbo.invoice_items', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.invoice_items
    (
        id INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
        invoice_id INT NOT NULL,
        item_description NVARCHAR(500) NOT NULL,
        quantity DECIMAL(18,2) NOT NULL,
        unit_rate DECIMAL(18,2) NOT NULL,
        line_total DECIMAL(18,2) NOT NULL,
        CONSTRAINT FK_invoice_items_invoices
            FOREIGN KEY (invoice_id) REFERENCES dbo.invoices(id)
            ON DELETE CASCADE
    );
END;
GO

-- Login audit table
IF OBJECT_ID(N'dbo.login_audit', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.login_audit
    (
        id INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
        user_id INT NOT NULL,
        username NVARCHAR(100) NOT NULL,
        computer_name NVARCHAR(150) NOT NULL,
        location NVARCHAR(200) NOT NULL,
        login_time DATETIME2(0) NOT NULL CONSTRAINT DF_login_audit_login_time DEFAULT (SYSUTCDATETIME())
    );
END;
GO

-- Helpful indexes
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_invoices_created_at' AND object_id = OBJECT_ID(N'dbo.invoices'))
BEGIN
    CREATE INDEX IX_invoices_created_at ON dbo.invoices (created_at DESC);
END;
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_invoices_invoice_type' AND object_id = OBJECT_ID(N'dbo.invoices'))
BEGIN
    CREATE INDEX IX_invoices_invoice_type ON dbo.invoices (invoice_type);
END;
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_invoice_items_invoice_id' AND object_id = OBJECT_ID(N'dbo.invoice_items'))
BEGIN
    CREATE INDEX IX_invoice_items_invoice_id ON dbo.invoice_items (invoice_id);
END;
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_customers_name' AND object_id = OBJECT_ID(N'dbo.customers'))
BEGIN
    CREATE INDEX IX_customers_name ON dbo.customers (name);
END;
GO

-- Seed admin login if missing
IF NOT EXISTS (SELECT 1 FROM dbo.users WHERE username = N'admin')
BEGIN
    INSERT INTO dbo.users
        (username, password_hash, password, is_admin, computer_name, location)
    VALUES
        (N'admin', NULL, N'admin123', 1, N'ADMIN-PC', N'Head Office');
END;
GO

PRINT 'Tables and seed data created successfully.';
GO
