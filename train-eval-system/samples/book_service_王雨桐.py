import pymysql

conn = pymysql.connect(host="127.0.0.1", user="root", password="123456", database="lib")


def all_books():
    cur = conn.cursor()
    cur.execute("select * from book")
    return cur.fetchall()


def borrow(name):
    cur = conn.cursor()
    sql = "select * from book where name='" + name + "'"
    cur.execute(sql)
    row = cur.fetchone()
    print("借阅", row)
    return row


def give_back(name):
    # TODO 归还逻辑还没实现
    pass
