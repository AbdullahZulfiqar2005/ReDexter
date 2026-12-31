.class public Ldemo/Trip;
.super Ljava/lang/Object;

.field public points:I

.method public constructor <init>()V
    .locals 0
    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    return-void
.end method

.method public static title()Ljava/lang/String;
    .locals 1
    const-string v0, "Trail #1: "
    return-object v0
.end method

.method public static score()I
    .locals 2
    new-instance v0, Ldemo/Trip;
    invoke-direct {v0}, Ldemo/Trip;-><init>()V
    const/4 v1, 0x3
    iput v1, v0, Ldemo/Trip;->points:I
    invoke-virtual {v0}, Ldemo/Trip;->read()I
    move-result v1
    invoke-static {v1}, Ldemo/Trip;->sum(I)I
    move-result v1
    invoke-static {v1}, Ldemo/Trip;->bonus(I)I
    move-result v1
    return v1
.end method

.method public read()I
    .locals 1
    iget v0, p0, Ldemo/Trip;->points:I
    return v0
.end method

.method public static sum(I)I
    .locals 1
    const/4 v0, 0x0
    :again
    if-lez p0, :end
    add-int/2addr v0, p0
    add-int/lit8 p0, p0, -0x1
    goto :again
    :end
    return v0
.end method

.method public static bonus(I)I
    .locals 1
    sparse-switch p0, :table
    return p0
    :six
    add-int/lit8 v0, p0, 0x1
    return v0
    :ten
    add-int/lit8 v0, p0, 0x2
    return v0
    :table
    .sparse-switch
        0x6 -> :six
        0xa -> :ten
    .end sparse-switch
.end method
