import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
import sqlite3
from datetime import datetime
import matplotlib.pyplot as plt
import csv

try:
    from tkcalendar import DateEntry  
    HAS_CALENDAR = True
except ImportError:
    HAS_CALENDAR = False



class LibraryDB:
    def __init__(self, db_name="library.db"):
        self.conn = sqlite3.connect(db_name)
        self.create_tables()

    def create_tables(self):
        cur = self.conn.cursor()

        # Books table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS books (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                author TEXT NOT NULL,
                genre TEXT,
                total_copies INTEGER,
                available_copies INTEGER
            )
        """)

  
        cur.execute("""
            CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT,
                book_title TEXT,
                action TEXT,
                user TEXT
            )
        """)

      
        cur.execute("""
            CREATE TABLE IF NOT EXISTS user_activity (
                user TEXT PRIMARY KEY,
                borrowed INTEGER DEFAULT 0,
                returned INTEGER DEFAULT 0
            )
        """)

        self.conn.commit()

        cur.execute("SELECT COUNT(*) FROM books")
        if cur.fetchone()[0] == 0:
            sample_books = [
                ("To Kill a Mockingbird", "Harper Lee", "Classic Fiction", 15),
                ("1984", "George Orwell", "Dystopian", 20),
                ("The Great Gatsby", "F. Scott Fitzgerald", "Classic", 12),
                ("The Hobbit", "J.R.R. Tolkien", "Fantasy", 22),
                ("Harry Potter", "J.K. Rowling", "Fantasy", 25),
                ("The Alchemist", "Paulo Coelho", "Philosophy", 15),
                ("Sapiens", "Yuval Noah Harari", "History", 18),
            ]
            cur.executemany(
                "INSERT INTO books (title, author, genre, total_copies, available_copies) VALUES (?, ?, ?, ?, ?)",
                [(t, a, g, c, c) for t, a, g, c in sample_books]
            )
            self.conn.commit()


    def add_book(self, title, author, genre, copies):
        cur = self.conn.cursor()
        cur.execute("SELECT id, total_copies, available_copies FROM books WHERE LOWER(title)=LOWER(?) AND LOWER(author)=LOWER(?)",
                    (title, author))
        row = cur.fetchone()
        if row:
            book_id, total, available = row
            cur.execute("UPDATE books SET total_copies=?, available_copies=? WHERE id=?",
                        (total + copies, available + copies, book_id))
            self.conn.commit()
            return "merged"
        else:
            cur.execute("INSERT INTO books (title, author, genre, total_copies, available_copies) VALUES (?, ?, ?, ?, ?)",
                        (title, author, genre, copies, copies))
            self.conn.commit()
            return "added"

    def get_all_books(self):
        return self.conn.execute("SELECT title, author, genre, available_copies, total_copies FROM books").fetchall()

    def get_available_books(self):
        return self.conn.execute("SELECT title, author, genre, available_copies, total_copies FROM books WHERE available_copies > 0").fetchall()

    def search_books(self, query):
        q = f"%{query.lower()}%"
        return self.conn.execute("""
            SELECT title, author, genre, available_copies, total_copies
            FROM books
            WHERE LOWER(title) LIKE ? OR LOWER(author) LIKE ?
        """, (q, q)).fetchall()

    def run_query(self, expression):
        try:
            return self.conn.execute(
                f"SELECT title, author, genre, available_copies, total_copies FROM books WHERE {expression}"
            ).fetchall()
        except sqlite3.Error:
            return []

    def add_history(self, title, action, user):
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.conn.execute("INSERT INTO history (timestamp, book_title, action, user) VALUES (?, ?, ?, ?)",
                          (ts, title, action, user))
        self.conn.commit()

    def get_history(self):
        return self.conn.execute("SELECT timestamp, book_title, action, user FROM history ORDER BY id DESC").fetchall()

    def update_user_activity(self, user, borrowed=0, returned=0):
        cur = self.conn.cursor()
        cur.execute("SELECT user FROM user_activity WHERE user=?", (user,))
        if cur.fetchone():
            cur.execute("""
                UPDATE user_activity
                SET borrowed = borrowed + ?, returned = returned + ?
                WHERE user = ?
            """, (borrowed, returned, user))
        else:
            cur.execute("""
                INSERT INTO user_activity (user, borrowed, returned)
                VALUES (?, ?, ?)
            """, (user, borrowed, returned))
        self.conn.commit()

    def get_user_activity(self):
        return self.conn.execute("SELECT user, borrowed, returned FROM user_activity ORDER BY user ASC").fetchall()

    def get_user_activity_by_date(self, start_date, end_date):
        cur = self.conn.cursor()
        cur.execute("""
            SELECT user,
                SUM(CASE WHEN action LIKE 'Borrowed%' THEN 1 ELSE 0 END) as borrowed,
                SUM(CASE WHEN action LIKE 'Returned%' THEN 1 ELSE 0 END) as returned
            FROM history
            WHERE date(timestamp) BETWEEN date(?) AND date(?)
            GROUP BY user
            ORDER BY user ASC
        """, (start_date, end_date))
        return cur.fetchall()



class LibraryApp:
    def __init__(self, root):
        self.root = root
        self.root.title("📚 Library Management System")
        self.root.geometry("1100x750")
        self.dark_mode = True
        self.db = LibraryDB()
        self.setup_ui()
        self.show_all_books()
        self.update_history_tree()
        self.update_user_tree()

   
    def setup_ui(self):
        self.style = ttk.Style()
        self.set_theme()

        title_frame = tk.Frame(self.root, bg=self.bg)
        title_frame.pack(fill="x", pady=8)
        tk.Label(title_frame, text="📚 Library Management System", font=("Segoe UI", 20, "bold"),
                 bg=self.bg, fg=self.highlight).pack(pady=5)


        toolbar = tk.Frame(self.root, bg=self.bg)
        toolbar.pack(fill="x", pady=5)
        ttk.Button(toolbar, text="➕ Add", command=self.add_book_popup).pack(side="left", padx=6)
        ttk.Button(toolbar, text="🔍 Search", command=self.search_popup).pack(side="left", padx=6)
        ttk.Button(toolbar, text="📖 All", command=self.show_all_books).pack(side="left", padx=6)
        ttk.Button(toolbar, text="✅ Available", command=self.show_available).pack(side="left", padx=6)
        ttk.Button(toolbar, text="📥 Borrow", command=self.borrow_book).pack(side="left", padx=6)
        ttk.Button(toolbar, text="📤 Return", command=self.return_book).pack(side="left", padx=6)
        ttk.Button(toolbar, text="📊 Stats", command=self.show_stats).pack(side="left", padx=6)
        ttk.Button(toolbar, text="✨ Query", command=self.query_popup).pack(side="left", padx=6)
        ttk.Button(toolbar, text="📤 Export Users", command=self.export_user_report).pack(side="left", padx=6)
        ttk.Button(toolbar, text="🗓 Export by Date", command=self.export_user_report_by_date).pack(side="left", padx=6)
        ttk.Button(toolbar, text="🌗 Theme", command=self.toggle_theme).pack(side="right", padx=8)


        frame_books = tk.LabelFrame(self.root, text="Library Catalog", bg=self.bg, fg=self.fg)
        frame_books.pack(fill="both", expand=True, padx=10, pady=8)
        self.tree = ttk.Treeview(frame_books, columns=("Title", "Author", "Genre", "Status"), show="headings")
        for col in ("Title", "Author", "Genre", "Status"):
            self.tree.heading(col, text=col)
            self.tree.column(col, anchor="center", width=200)
        self.tree.pack(fill="both", expand=True)


        frame_history = tk.LabelFrame(self.root, text="Borrow / Return History", bg=self.bg, fg=self.fg)
        frame_history.pack(fill="both", expand=True, padx=10, pady=8)
        self.tree_history = ttk.Treeview(frame_history, columns=("Timestamp", "Book Title", "Action", "User"), show="headings")
        for col in ("Timestamp", "Book Title", "Action", "User"):
            self.tree_history.heading(col, text=col)
            self.tree_history.column(col, anchor="center", width=200)
        self.tree_history.pack(fill="both", expand=True)

        frame_users = tk.LabelFrame(self.root, text="User Activity Summary", bg=self.bg, fg=self.fg)
        frame_users.pack(fill="both", expand=True, padx=10, pady=8)
        self.tree_users = ttk.Treeview(frame_users, columns=("User", "Borrowed", "Returned"), show="headings")
        for col in ("User", "Borrowed", "Returned"):
            self.tree_users.heading(col, text=col)
            self.tree_users.column(col, anchor="center", width=200)
        self.tree_users.pack(fill="both", expand=True)

    def set_theme(self):
        if self.dark_mode:
            self.bg, self.fg, self.highlight = "#1e1e1e", "#ffffff", "#00BFFF"
        else:
            self.bg, self.fg, self.highlight = "#f9f9f9", "#000000", "#0078D7"
        self.root.configure(bg=self.bg)
        self.style.theme_use("clam")
        self.style.configure("TButton", font=("Segoe UI", 10, "bold"), padding=5,
                             background=self.highlight, foreground="white")
        self.style.map("TButton", background=[("active", "#005a9e")])
        self.style.configure("Treeview", rowheight=28, font=("Segoe UI", 10), background=self.bg,
                             fieldbackground=self.bg, foreground=self.fg)
        self.style.configure("Treeview.Heading", font=("Segoe UI", 11, "bold"))

    def toggle_theme(self):
        self.dark_mode = not self.dark_mode
        self.set_theme()


    def update_tree(self, rows):
        for i in self.tree.get_children():
            self.tree.delete(i)
        for title, author, genre, avail, total in rows:
            status = f"{avail}/{total} available"
            self.tree.insert("", "end", values=(title, author, genre, status))

    def update_history_tree(self):
        for i in self.tree_history.get_children():
            self.tree_history.delete(i)
        for record in self.db.get_history():
            self.tree_history.insert("", "end", values=record)

    def update_user_tree(self):
        for i in self.tree_users.get_children():
            self.tree_users.delete(i)
        for user, borrowed, returned in self.db.get_user_activity():
            self.tree_users.insert("", "end", values=(user, borrowed, returned))


    def show_all_books(self):
        self.update_tree(self.db.get_all_books())

    def show_available(self):
        self.update_tree(self.db.get_available_books())

    def add_book_popup(self):
        popup = tk.Toplevel(self.root)
        popup.title("Add New Book")
        popup.geometry("400x350")
        popup.configure(bg=self.bg)

        tk.Label(popup, text="Title:", bg=self.bg, fg=self.fg).pack(pady=5)
        e1 = tk.Entry(popup); e1.pack()
        tk.Label(popup, text="Author:", bg=self.bg, fg=self.fg).pack(pady=5)
        e2 = tk.Entry(popup); e2.pack()
        tk.Label(popup, text="Genre:", bg=self.bg, fg=self.fg).pack(pady=5)
        e3 = tk.Entry(popup); e3.pack()
        tk.Label(popup, text="Copies:", bg=self.bg, fg=self.fg).pack(pady=5)
        e4 = tk.Entry(popup); e4.insert(0, "1"); e4.pack()

        def add_book():
            try:
                copies = int(e4.get())
            except ValueError:
                messagebox.showerror("Error", "Copies must be numeric.")
                return
            res = self.db.add_book(e1.get(), e2.get(), e3.get(), copies)
            self.show_all_books()
            popup.destroy()
            msg = "merged (copies added)" if res == "merged" else "added"
            messagebox.showinfo("Success", f"'{e1.get()}' {msg} successfully.")

        ttk.Button(popup, text="Add", command=add_book).pack(pady=10)

    def borrow_book(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("Select", "Select a book to borrow.")
            return
        title = self.tree.item(sel[0])["values"][0]
        user = simpledialog.askstring("Borrow Book", "Enter your name:")
        if not user:
            return

        count = simpledialog.askinteger("Borrow Copies", "How many copies do you want to borrow?", minvalue=1)
        if not count:
            return

        cur = self.db.conn.cursor()
        cur.execute("SELECT available_copies FROM books WHERE title=?", (title,))
        row = cur.fetchone()
        if not row:
            messagebox.showerror("Error", "Book not found.")
            return
        available = row[0]
        if available < count:
            messagebox.showerror("Error", f"Only {available} copies are available.")
            return

        cur.execute("UPDATE books SET available_copies = available_copies - ? WHERE title=?", (count, title))
        self.db.add_history(title, f"Borrowed ({count})", user)
        self.db.update_user_activity(user, borrowed=count)
        self.db.conn.commit()

        self.show_all_books()
        self.update_history_tree()
        self.update_user_tree()
        messagebox.showinfo("Borrowed", f"{user} borrowed {count} copies of '{title}'.")

    def return_book(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("Select", "Select a book to return.")
            return
        title = self.tree.item(sel[0])["values"][0]
        user = simpledialog.askstring("Return Book", "Enter your name:")
        if not user:
            return

        count = simpledialog.askinteger("Return Copies", "How many copies do you want to return?", minvalue=1)
        if not count:
            return

        cur = self.db.conn.cursor()
        cur.execute("SELECT available_copies, total_copies FROM books WHERE title=?", (title,))
        row = cur.fetchone()
        if not row:
            messagebox.showerror("Error", "Book not found.")
            return
        available, total = row
        if available + count > total:
            messagebox.showerror("Error", f"You cannot return more than total copies ({total}).")
            return

        cur.execute("UPDATE books SET available_copies = available_copies + ? WHERE title=?", (count, title))
        self.db.add_history(title, f"Returned ({count})", user)
        self.db.update_user_activity(user, returned=count)
        self.db.conn.commit()

        self.show_all_books()
        self.update_history_tree()
        self.update_user_tree()
        messagebox.showinfo("Returned", f"{user} returned {count} copies of '{title}'.")

    def search_popup(self):
        popup = tk.Toplevel(self.root)
        popup.title("Search Book")
        popup.geometry("350x200")
        popup.configure(bg=self.bg)
        tk.Label(popup, text="Search by Title or Author:", bg=self.bg, fg=self.fg).pack(pady=8)
        e = tk.Entry(popup); e.pack()
        ttk.Button(popup, text="Search", command=lambda: (self.update_tree(self.db.search_books(e.get())), popup.destroy())).pack(pady=10)

    def query_popup(self):
        popup = tk.Toplevel(self.root)
        popup.title("Run SQL Query (WHERE clause only)")
        popup.geometry("600x250")
        popup.configure(bg=self.bg)
        tk.Label(popup, text="Enter SQL WHERE clause (e.g. total_copies > 3 AND genre LIKE '%Fiction%')",
                 bg=self.bg, fg=self.fg, wraplength=550).pack(pady=8)
        e = tk.Entry(popup, width=80); e.pack(pady=6)
        ttk.Button(popup, text="Run", command=lambda: (self.update_tree(self.db.run_query(e.get())), popup.destroy())).pack(pady=10)

    def export_user_report(self):
        filename = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV files", "*.csv")])
        if not filename:
            return
        data = self.db.get_user_activity()
        if not data:
            messagebox.showinfo("Info", "No user data to export.")
            return
        with open(filename, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["User", "Borrowed", "Returned"])
            writer.writerows(data)
        messagebox.showinfo("Exported", f"User report saved at:\n{filename}")

    def export_user_report_by_date(self):
        popup = tk.Toplevel(self.root)
        popup.title("Export User Report (Date Range)")
        popup.geometry("400x300")
        popup.configure(bg=self.bg)

        tk.Label(popup, text="Start Date:", bg=self.bg, fg=self.fg).pack(pady=5)
        start_entry = DateEntry(popup, date_pattern='yyyy-mm-dd') if HAS_CALENDAR else tk.Entry(popup)
        start_entry.pack()

        tk.Label(popup, text="End Date:", bg=self.bg, fg=self.fg).pack(pady=5)
        end_entry = DateEntry(popup, date_pattern='yyyy-mm-dd') if HAS_CALENDAR else tk.Entry(popup)
        end_entry.pack()

        def run_export():
            start_date = start_entry.get().strip()
            end_date = end_entry.get().strip()
            if not start_date or not end_date:
                messagebox.showwarning("Missing", "Please enter both start and end dates.")
                return

            data = self.db.get_user_activity_by_date(start_date, end_date)
            if not data:
                messagebox.showinfo("No Data", "No user activity found in that date range.")
                return

            filename = filedialog.asksaveasfilename(
                defaultextension=".csv",
                filetypes=[("CSV files", "*.csv")],
                title="Save User Report As"
            )
            if not filename:
                return

            try:
                with open(filename, "w", newline="", encoding="utf-8") as f:
                    writer = csv.writer(f)
                    writer.writerow(["User", "Total Borrowed", "Total Returned", "From", "To"])
                    for row in data:
                        writer.writerow(list(row) + [start_date, end_date])
                messagebox.showinfo("Success", f"Report exported successfully:\n{filename}")
                popup.destroy()
            except Exception as e:
                messagebox.showerror("Error", f"Export failed:\n{e}")

        ttk.Button(popup, text="Export", command=run_export).pack(pady=15)

    def show_stats(self):
        cur = self.db.conn.cursor()
        cur.execute("SELECT genre, SUM(total_copies), SUM(available_copies) FROM books GROUP BY genre")
        rows = cur.fetchall()
        if not rows:
            messagebox.showinfo("No Data", "No books to display stats.")
            return
        genres = [r[0] for r in rows]
        totals = [r[1] for r in rows]
        avails = [r[2] for r in rows]

        plt.figure(figsize=(8, 5))
        plt.bar(genres, totals, label="Total Copies")
        plt.bar(genres, avails, label="Available Copies", alpha=0.7)
        plt.title("Books per Genre")
        plt.xlabel("Genre")
        plt.ylabel("Copies")
        plt.legend()
        plt.show()



if __name__ == "__main__":
    root = tk.Tk()
    app = LibraryApp(root)
    root.mainloop()
