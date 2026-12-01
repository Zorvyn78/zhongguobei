"""学生信息管理服务模块
对应实训要求的"学生管理模块"与"成绩管理模块"实现
"""
import sqlite3

DB = "school.db"


class StudentService:
    """学生业务逻辑：提供增删改查能力"""

    def __init__(self):
        self.conn = sqlite3.connect(DB, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row

    def list_students(self, keyword="", page=1, size=10):
        # 分页查询，支持按姓名模糊搜索
        sql = "SELECT * FROM student WHERE name LIKE ? ORDER BY id DESC LIMIT ? OFFSET ?"
        rows = self.conn.execute(sql, (f"%{keyword}%", size, (page - 1) * size)).fetchall()
        return [dict(r) for r in rows]

    def add_student(self, no, name, major):
        # 新增学生，学号唯一
        try:
            self.conn.execute("INSERT INTO student(no,name,major) VALUES(?,?,?)", (no, name, major))
            self.conn.commit()
            return True
        except Exception as e:
            print("add failed", e)
            return False

    def avg_score(self, course_id):
        # 计算课程平均分
        row = self.conn.execute("SELECT AVG(score) v FROM score WHERE course_id=?", (course_id,)).fetchone()
        return round(row["v"] or 0, 2)
