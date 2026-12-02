using System.Globalization;
using Microsoft.Data.Sqlite;

namespace Mochi;

internal static class Program
{
    [STAThread]
    private static void Main()
    {
        ApplicationConfiguration.Initialize();
        Application.Run(new MochiForm());
    }
}

internal sealed class MochiForm : Form
{
    private readonly string _databasePath;
    private readonly Label _statusLabel;
    private readonly ListBox _messagesList;
    private readonly TextBox _messageInput;
    private readonly Button _sendButton;
    private bool _databaseReady;

    public MochiForm()
    {
        _databasePath = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "Mochi",
            "mochi.db");

        Text = "Mochi Central";
        StartPosition = FormStartPosition.CenterScreen;
        MinimumSize = new Size(680, 440);
        Size = new Size(900, 620);
        BackColor = Color.FromArgb(20, 24, 33);
        ForeColor = Color.White;
        Font = new Font("Segoe UI", 10F);

        _statusLabel = new Label
        {
            AutoSize = true,
            ForeColor = Color.LightGray,
            Text = "Starting Mochi..."
        };

        _messagesList = new ListBox
        {
            Dock = DockStyle.Fill,
            BackColor = Color.FromArgb(29, 35, 47),
            ForeColor = Color.White,
            BorderStyle = BorderStyle.FixedSingle,
            Font = new Font("Consolas", 10F),
            IntegralHeight = false,
            HorizontalScrollbar = true
        };

        _messageInput = new TextBox
        {
            Dock = DockStyle.Fill,
            PlaceholderText = "Write a message to Mochi...",
            Font = new Font("Segoe UI", 11F),
            BackColor = Color.FromArgb(29, 35, 47),
            ForeColor = Color.White,
            BorderStyle = BorderStyle.FixedSingle
        };

        _sendButton = new Button
        {
            Text = "Save message",
            AutoSize = true,
            Height = 36,
            BackColor = Color.FromArgb(65, 105, 160),
            ForeColor = Color.White,
            FlatStyle = FlatStyle.Flat,
            Enabled = false,
            Margin = new Padding(8, 0, 0, 0)
        };
        _sendButton.FlatAppearance.BorderSize = 0;
        _sendButton.Click += (_, _) => SaveCurrentMessage();
        _messageInput.KeyDown += (_, e) =>
        {
            if (e.KeyCode == Keys.Enter && !e.Shift)
            {
                e.SuppressKeyPress = true;
                SaveCurrentMessage();
            }
        };

        BuildLayout();
        InitializeDatabase();
        RefreshMessages();
    }

    private void BuildLayout()
    {
        var layout = new TableLayoutPanel
        {
            Dock = DockStyle.Fill,
            ColumnCount = 1,
            RowCount = 5,
            Padding = new Padding(20),
            BackColor = BackColor
        };

        layout.RowStyles.Add(new RowStyle(SizeType.Absolute, 64));
        layout.RowStyles.Add(new RowStyle(SizeType.Absolute, 38));
        layout.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
        layout.RowStyles.Add(new RowStyle(SizeType.Absolute, 54));
        layout.RowStyles.Add(new RowStyle(SizeType.Absolute, 24));

        var heading = new Label
        {
            Dock = DockStyle.Fill,
            Text = "MOCHI CENTRAL",
            Font = new Font("Segoe UI", 19F, FontStyle.Bold),
            ForeColor = Color.White,
            TextAlign = ContentAlignment.MiddleLeft
        };

        var statusPanel = new Panel
        {
            Dock = DockStyle.Fill,
            Padding = new Padding(2, 5, 2, 5)
        };
        statusPanel.Controls.Add(_statusLabel);

        var inputPanel = new TableLayoutPanel
        {
            Dock = DockStyle.Fill,
            ColumnCount = 2,
            RowCount = 1
        };
        inputPanel.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        inputPanel.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
        inputPanel.Controls.Add(_messageInput, 0, 0);
        inputPanel.Controls.Add(_sendButton, 1, 0);

        layout.Controls.Add(heading, 0, 0);
        layout.Controls.Add(statusPanel, 0, 1);
        layout.Controls.Add(_messagesList, 0, 2);
        layout.Controls.Add(inputPanel, 0, 3);

        var footer = new Label
        {
            Dock = DockStyle.Bottom,
            Height = 24,
            TextAlign = ContentAlignment.MiddleLeft,
            ForeColor = Color.Gray,
            Font = new Font("Segoe UI", 8.5F),
            Text = "Local foundation only · Agent connections and GitHub backups are not enabled yet"
        };
        layout.Controls.Add(footer, 0, 4);

        Controls.Add(layout);
    }

    private void InitializeDatabase()
    {
        try
        {
            Directory.CreateDirectory(Path.GetDirectoryName(_databasePath)!);

            using var connection = OpenDatabase();
            using var command = connection.CreateCommand();

            command.CommandText = """
                CREATE TABLE IF NOT EXISTS messages (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    sender      TEXT NOT NULL,
                    body        TEXT NOT NULL CHECK (length(trim(body)) > 0),
                    created_utc TEXT NOT NULL
                );
                """;
            command.ExecuteNonQuery();

            using var seedCommand = connection.CreateCommand();
            seedCommand.CommandText = """
                INSERT INTO messages (sender, body, created_utc)
                SELECT 'MOCHI', 'Local memory initialized.', $createdUtc
                WHERE NOT EXISTS (SELECT 1 FROM messages);
                """;
            seedCommand.Parameters.AddWithValue(
                "$createdUtc",
                DateTimeOffset.UtcNow.ToString("O", CultureInfo.InvariantCulture));
            seedCommand.ExecuteNonQuery();

            _databaseReady = true;
            _statusLabel.Text = "ONLINE  ·  Local database ready";
            _statusLabel.ForeColor = Color.LightGreen;
            _sendButton.Enabled = true;
        }
        catch (Exception ex)
        {
            _databaseReady = false;
            _statusLabel.Text = "OFFLINE  ·  Database could not be opened";
            _statusLabel.ForeColor = Color.Salmon;
            MessageBox.Show(
                this,
                $"Mochi could not open its local database.\n\n{ex.Message}",
                "Mochi startup error",
                MessageBoxButtons.OK,
                MessageBoxIcon.Error);
        }
    }

    private SqliteConnection OpenDatabase()
    {
        var connection = new SqliteConnection(
            new SqliteConnectionStringBuilder
            {
                DataSource = _databasePath,
                Mode = SqliteOpenMode.ReadWriteCreate
            }.ToString());

        connection.Open();
        return connection;
    }

    private void SaveCurrentMessage()
    {
        var body = _messageInput.Text.Trim();

        if (!_databaseReady || body.Length == 0)
        {
            return;
        }

        try
        {
            using var connection = OpenDatabase();
            using var command = connection.CreateCommand();

            command.CommandText = """
                INSERT INTO messages (sender, body, created_utc)
                VALUES ($sender, $body, $createdUtc);
                """;
            command.Parameters.AddWithValue("$sender", "YOU");
            command.Parameters.AddWithValue("$body", body);
            command.Parameters.AddWithValue(
                "$createdUtc",
                DateTimeOffset.UtcNow.ToString("O", CultureInfo.InvariantCulture));
            command.ExecuteNonQuery();

            _messageInput.Clear();
            RefreshMessages();
            _statusLabel.Text = "ONLINE  ·  Message saved locally";
            _statusLabel.ForeColor = Color.LightGreen;
        }
        catch (Exception ex)
        {
            _statusLabel.Text = "WARNING  ·  Message was not saved";
            _statusLabel.ForeColor = Color.Salmon;
            MessageBox.Show(
                this,
                $"Mochi could not save that message.\n\n{ex.Message}",
                "Save error",
                MessageBoxButtons.OK,
                MessageBoxIcon.Error);
        }
    }

    private void RefreshMessages()
    {
        if (!_databaseReady)
        {
            return;
        }

        try
        {
            var rows = new List<string>();

            using var connection = OpenDatabase();
            using var command = connection.CreateCommand();
            command.CommandText = """
                SELECT sender, body, created_utc
                FROM messages
                ORDER BY id DESC
                LIMIT 200;
                """;

            using var reader = command.ExecuteReader();
            while (reader.Read())
            {
                var sender = reader.GetString(0);
                var body = reader.GetString(1);
                var createdUtc = reader.GetString(2);
                var localTime = DateTimeOffset.Parse(
                    createdUtc,
                    CultureInfo.InvariantCulture,
                    DateTimeStyles.RoundtripKind).ToLocalTime();

                rows.Add($"{localTime:yyyy-MM-dd HH:mm:ss}  [{sender}]  {body}");
            }

            rows.Reverse();
            _messagesList.BeginUpdate();
            _messagesList.Items.Clear();
            _messagesList.Items.AddRange(rows.Cast<object>().ToArray());
            _messagesList.EndUpdate();
        }
        catch (Exception ex)
        {
            _statusLabel.Text = "WARNING  ·  Could not load saved messages";
            _statusLabel.ForeColor = Color.Salmon;
            MessageBox.Show(
                this,
                $"Mochi could not load its saved messages.\n\n{ex.Message}",
                "Memory error",
                MessageBoxButtons.OK,
                MessageBoxIcon.Error);
        }
    }
}
