.class public Ldemo/Counter;
.super Ljava/lang/Object;

.method public static synthetic count(I)V
    .locals 1
    .param p0, "limit"
    const/4 v0, 0x0
    :loop
    if-ge v0, p0, :exit
    add-int/lit8 v0, v0, 0x1
    goto :loop
    :exit
    const/16 v0, 0x2a
    invoke-static {v0}, Ldemo/Counter;->show(I)V
    return-void
.end method

.method public static show(I)V
    .locals 0
    return-void
.end method
