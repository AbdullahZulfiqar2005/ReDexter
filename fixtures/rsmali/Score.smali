.class public Ldemo/Score;
.super Ljava/lang/Object;

.method public twice(I)I
    .registers 3
    .line 6
    mul-int/lit8 v0, p1, 0x2
    return v0
.end method

.method public static sumDown(I)I
    .locals 1
    const/4 v0, 0x0
    :again
    if-lez p0, :end
    add-int v0, v0, p0
    add-int/lit8 p0, p0, -0x1
    goto :again
    :end
    return v0
.end method
