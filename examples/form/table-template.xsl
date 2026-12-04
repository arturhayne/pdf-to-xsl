<?xml version='1.0' encoding='utf-8'?>
<xsl:stylesheet
    xmlns:fo="http://www.w3.org/1999/XSL/Format"
    xmlns:xsl="http://www.w3.org/1999/XSL/Transform"
    version="1.0">
    <xsl:output method="xml" encoding="UTF-8" indent="no" />
    <!-- Generated PDF layout with explicit XML bindings. -->
    <xsl:template match="/">
        <fo:root font-family="Helvetica" font-size="7pt" line-height="9pt">
            <fo:layout-master-set>
                <fo:simple-page-master master-name="page-1" page-width="792pt" page-height="612pt" margin="20pt">
                    <fo:region-body margin="0pt" />
                </fo:simple-page-master>
            </fo:layout-master-set>
            <fo:page-sequence master-reference="page-1" force-page-count="no-force">
                <fo:flow flow-name="xsl-region-body">
                    <xsl:call-template name="page-1" />
                </fo:flow>
            </fo:page-sequence>
        </fo:root>
    </xsl:template>
    <xsl:attribute-set name="cell">
        <xsl:attribute name="border">0.5pt solid black</xsl:attribute>
        <xsl:attribute name="padding">3pt</xsl:attribute>
    </xsl:attribute-set>
    <xsl:attribute-set name="caption">
        <xsl:attribute name="font-size">8pt</xsl:attribute>
        <xsl:attribute name="font-weight">bold</xsl:attribute>
        <xsl:attribute name="line-height">10pt</xsl:attribute>
    </xsl:attribute-set>
    <xsl:attribute-set name="value">
        <xsl:attribute name="font-size">7pt</xsl:attribute>
        <xsl:attribute name="font-weight">normal</xsl:attribute>
    </xsl:attribute-set>
    <xsl:attribute-set name="title">
        <xsl:attribute name="font-size">14pt</xsl:attribute>
        <xsl:attribute name="line-height">17pt</xsl:attribute>
        <xsl:attribute name="font-weight">bold</xsl:attribute>
        <xsl:attribute name="text-align">center</xsl:attribute>
    </xsl:attribute-set>
    <xsl:template name="field-fax">
        <fo:block
            font-family="Helvetica"
            font-size="7pt"
            font-weight="normal"
            font-style="normal"
            color="#000000"
            line-height="8.4pt"
            text-align="left"
            wrap-option="no-wrap"
            linefeed-treatment="preserve"
            white-space-collapse="false"
            white-space-treatment="preserve"
            hyphenate="false"
            space-after="0pt">
            <xsl:value-of select="/document/fax" />
        </fo:block>
    </xsl:template>
    <xsl:template name="field-note">
        <fo:block
            font-family="Helvetica"
            font-size="7pt"
            font-weight="normal"
            font-style="normal"
            color="#000000"
            line-height="9pt"
            text-align="left"
            wrap-option="wrap"
            linefeed-treatment="preserve"
            white-space-collapse="false"
            white-space-treatment="preserve"
            hyphenate="false"
            space-after="0pt">
            <xsl:value-of select="/document/nrd" />
        </fo:block>
    </xsl:template>
    <xsl:template name="field-option-a">
        <fo:block
            font-family="DejaVu Sans"
            font-size="10pt"
            font-weight="normal"
            font-style="normal"
            color="#000000"
            line-height="12pt"
            text-align="left"
            wrap-option="wrap"
            linefeed-treatment="preserve"
            white-space-collapse="false"
            white-space-treatment="preserve"
            hyphenate="false"
            space-after="0pt">
            <xsl:choose>
                <xsl:when test="/document/approved = 'true'">☒</xsl:when>
                <xsl:otherwise>☐</xsl:otherwise>
            </xsl:choose>
        </fo:block>
    </xsl:template>
    <xsl:template name="field-option-b">
        <fo:block
            font-family="DejaVu Sans"
            font-size="10pt"
            font-weight="normal"
            font-style="normal"
            color="#000000"
            line-height="12pt"
            text-align="left"
            wrap-option="wrap"
            linefeed-treatment="preserve"
            white-space-collapse="false"
            white-space-treatment="preserve"
            hyphenate="false"
            space-after="0pt">
            <xsl:choose>
                <xsl:when test="/document/other = 'true'">☒</xsl:when>
                <xsl:otherwise>☐</xsl:otherwise>
            </xsl:choose>
        </fo:block>
    </xsl:template>
    <xsl:template name="field-phone">
        <fo:block
            font-family="Helvetica"
            font-size="7pt"
            font-weight="normal"
            font-style="normal"
            color="#000000"
            line-height="8.4pt"
            text-align="left"
            wrap-option="no-wrap"
            linefeed-treatment="preserve"
            white-space-collapse="false"
            white-space-treatment="preserve"
            hyphenate="false"
            space-after="0pt">
            <xsl:value-of select="/document/phone" />
        </fo:block>
    </xsl:template>
    <xsl:template name="field-references">
        <fo:block
            font-family="Helvetica"
            font-size="7pt"
            font-weight="normal"
            font-style="normal"
            color="#000000"
            line-height="10pt"
            text-align="left"
            wrap-option="no-wrap"
            linefeed-treatment="preserve"
            white-space-collapse="false"
            white-space-treatment="preserve"
            hyphenate="false"
            space-after="0pt">
            <fo:inline font-family="Helvetica" font-size="8pt" font-weight="bold">
                <xsl:text>HDN: </xsl:text>
            </fo:inline>
            <fo:inline font-size="7pt" font-weight="normal">
                <xsl:value-of select="/document/hdn" />
            </fo:inline>
            <fo:leader leader-pattern="space" leader-length="14pt" />
            <fo:inline font-family="Helvetica" font-size="8pt" font-weight="bold">
                <xsl:text>CDN: </xsl:text>
            </fo:inline>
            <fo:inline font-size="7pt" font-weight="normal">
                <xsl:value-of select="/document/cdn" />
            </fo:inline>
            <fo:leader leader-pattern="space" leader-length="14pt" />
            <fo:inline font-family="Helvetica" font-size="8pt" font-weight="bold">
                <xsl:text>CLIENTE: </xsl:text>
            </fo:inline>
            <fo:inline font-size="7pt" font-weight="normal">
                <xsl:value-of select="/document/client" />
            </fo:inline>
            <fo:leader leader-pattern="space" leader-length="14pt" />
            <fo:inline font-family="Helvetica" font-size="8pt" font-weight="bold">
                <xsl:text>ORDEM DO CLIENTE: </xsl:text>
            </fo:inline>
            <fo:inline font-size="7pt" font-weight="normal">
                <xsl:value-of select="/document/customer_order" />
            </fo:inline>
        </fo:block>
    </xsl:template>
    <xsl:template name="field-remarks">
        <fo:block font-family="Helvetica" font-size="7pt" font-weight="normal" font-style="normal" color="#000000">
            <xsl:for-each select="/document/remarks/remark">
                <fo:block
                    line-height="9pt"
                    text-align="left"
                    wrap-option="wrap"
                    linefeed-treatment="preserve"
                    white-space-collapse="false"
                    white-space-treatment="preserve"
                    hyphenate="false"
                    space-after="2pt">
                    <xsl:value-of select="." />
                </fo:block>
            </xsl:for-each>
        </fo:block>
    </xsl:template>
    <xsl:template name="field-work-order">
        <fo:block
            font-family="Helvetica"
            font-size="8pt"
            font-weight="normal"
            font-style="normal"
            color="#000000"
            line-height="9.6pt"
            text-align="center"
            wrap-option="no-wrap"
            linefeed-treatment="preserve"
            white-space-collapse="false"
            white-space-treatment="preserve"
            hyphenate="false"
            space-after="0pt">
            <xsl:value-of select="/document/work_order" />
        </fo:block>
    </xsl:template>
    <xsl:template name="page-1">
        <fo:table table-layout="fixed" width="100%" border-collapse="collapse">
            <fo:table-column column-width="38%" />
            <fo:table-column column-width="42%" />
            <fo:table-column column-width="20%" />
            <fo:table-header>
                <fo:table-row>
                    <fo:table-cell xsl:use-attribute-sets="cell" number-columns-spanned="3">
                        <fo:block
                            xsl:use-attribute-sets="title"
                            font-family="Helvetica"
                            font-style="normal"
                            color="#000000">
                            <xsl:text>FORMULÁRIO - EXEMPLO FICTÍCIO</xsl:text>
                        </fo:block>
                    </fo:table-cell>
                </fo:table-row>
                <fo:table-row>
                    <fo:table-cell xsl:use-attribute-sets="cell">
                        <fo:block
                            xsl:use-attribute-sets="caption"
                            font-family="Helvetica"
                            font-style="normal"
                            color="#000000">
                            <xsl:text>4. Empresa (Organization)</xsl:text>
                        </fo:block>
                        <fo:block
                            xsl:use-attribute-sets="value"
                            font-family="Helvetica"
                            font-style="normal"
                            line-height="8.4pt"
                            color="#000000">
                            <xsl:text>OFICINA FICTÍCIA LTDA.</xsl:text>
                        </fo:block>
                    </fo:table-cell>
                    <fo:table-cell xsl:use-attribute-sets="cell">
                        <fo:table table-layout="fixed" width="100%" border-collapse="collapse">
                            <fo:table-column column-width="55%" />
                            <fo:table-column column-width="45%" />
                            <fo:table-body>
                                <fo:table-row>
                                    <fo:table-cell>
                                        <fo:block
                                            font-family="Helvetica"
                                            font-weight="normal"
                                            font-style="normal"
                                            font-size="8pt"
                                            line-height="9.6pt"
                                            color="#000000">
                                            <xsl:text>Rua Exemplo, 123</xsl:text>
                                        </fo:block>
                                        <fo:block
                                            font-family="Helvetica"
                                            font-weight="normal"
                                            font-style="normal"
                                            font-size="8pt"
                                            line-height="9.6pt"
                                            color="#000000">
                                            <xsl:text>Petrópolis-RJ</xsl:text>
                                        </fo:block>
                                        <fo:block
                                            font-family="Helvetica"
                                            font-weight="normal"
                                            font-style="normal"
                                            font-size="8pt"
                                            line-height="9.6pt"
                                            color="#000000">
                                            <xsl:text>Brasil</xsl:text>
                                        </fo:block>
                                    </fo:table-cell>
                                    <fo:table-cell>
                                        <fo:table table-layout="fixed" width="100%" border-collapse="collapse">
                                            <fo:table-column column-width="30%" />
                                            <fo:table-column column-width="70%" />
                                            <fo:table-body>
                                                <fo:table-row>
                                                    <fo:table-cell>
                                                        <fo:block
                                                            font-family="Helvetica"
                                                            font-weight="bold"
                                                            font-style="normal"
                                                            font-size="7pt"
                                                            line-height="8.4pt"
                                                            color="#000000">
                                                            <xsl:text>Telefone:</xsl:text>
                                                        </fo:block>
                                                    </fo:table-cell>
                                                    <fo:table-cell>
                                                        <xsl:call-template name="field-phone" />
                                                    </fo:table-cell>
                                                </fo:table-row>
                                                <fo:table-row>
                                                    <fo:table-cell>
                                                        <fo:block
                                                            font-family="Helvetica"
                                                            font-weight="bold"
                                                            font-style="normal"
                                                            font-size="7pt"
                                                            line-height="8.4pt"
                                                            color="#000000">
                                                            <xsl:text>Fax:</xsl:text>
                                                        </fo:block>
                                                    </fo:table-cell>
                                                    <fo:table-cell>
                                                        <xsl:call-template name="field-fax" />
                                                    </fo:table-cell>
                                                </fo:table-row>
                                            </fo:table-body>
                                        </fo:table>
                                    </fo:table-cell>
                                </fo:table-row>
                            </fo:table-body>
                        </fo:table>
                    </fo:table-cell>
                    <fo:table-cell xsl:use-attribute-sets="cell">
                        <fo:block
                            xsl:use-attribute-sets="caption"
                            font-family="Helvetica"
                            font-style="normal"
                            color="#000000">
                            <xsl:text>5. Ordem de Serviço</xsl:text>
                        </fo:block>
                        <xsl:call-template name="field-work-order" />
                    </fo:table-cell>
                </fo:table-row>
            </fo:table-header>
            <fo:table-body>
                <fo:table-row>
                    <fo:table-cell xsl:use-attribute-sets="cell" number-columns-spanned="3">
                        <fo:block
                            xsl:use-attribute-sets="caption"
                            font-family="Helvetica"
                            font-style="normal"
                            color="#000000">
                            <xsl:text>Peça / número / quantidade</xsl:text>
                        </fo:block>
                        <fo:block
                            xsl:use-attribute-sets="value"
                            font-family="Helvetica"
                            font-style="normal"
                            line-height="9.6pt"
                            color="#000000">
                            <xsl:text>ENGINE - TEST-001 - 1</xsl:text>
                        </fo:block>
                    </fo:table-cell>
                </fo:table-row>
                <fo:table-row>
                    <fo:table-cell xsl:use-attribute-sets="cell" number-columns-spanned="3">
                        <fo:block
                            xsl:use-attribute-sets="caption"
                            font-family="Helvetica"
                            font-style="normal"
                            color="#000000">
                            <xsl:text>12. Observações (Remarks)</xsl:text>
                        </fo:block>
                        <xsl:call-template name="field-remarks" />
                    </fo:table-cell>
                </fo:table-row>
                <fo:table-row>
                    <fo:table-cell xsl:use-attribute-sets="cell" number-columns-spanned="3">
                        <xsl:call-template name="field-references" />
                    </fo:table-cell>
                </fo:table-row>
                <fo:table-row>
                    <fo:table-cell xsl:use-attribute-sets="cell" number-columns-spanned="3">
                        <xsl:call-template name="field-note" />
                        <fo:block
                            font-family="Helvetica"
                            font-weight="bold"
                            font-style="normal"
                            font-size="5.5pt"
                            line-height="6.6pt"
                            color="#000000">
                            <xsl:text>Partes com vida limitada devem ser acompanhadas de histórico de manutenção.</xsl:text>
                        </fo:block>
                    </fo:table-cell>
                </fo:table-row>
                <fo:table-row height="64pt">
                    <fo:table-cell xsl:use-attribute-sets="cell" background-color="#dddddd">
                        <fo:block>
                            <xsl:text />
                        </fo:block>
                    </fo:table-cell>
                    <fo:table-cell xsl:use-attribute-sets="cell" number-columns-spanned="2">
                        <fo:table table-layout="fixed" width="100%" border-collapse="collapse">
                            <fo:table-column column-width="8%" />
                            <fo:table-column column-width="42%" />
                            <fo:table-column column-width="8%" />
                            <fo:table-column column-width="42%" />
                            <fo:table-body>
                                <fo:table-row>
                                    <fo:table-cell>
                                        <xsl:call-template name="field-option-a" />
                                    </fo:table-cell>
                                    <fo:table-cell>
                                        <fo:block
                                            font-family="Helvetica"
                                            font-weight="normal"
                                            font-style="normal"
                                            font-size="7pt"
                                            line-height="8.4pt"
                                            color="#000000">
                                            <xsl:text>Opção A</xsl:text>
                                        </fo:block>
                                    </fo:table-cell>
                                    <fo:table-cell>
                                        <xsl:call-template name="field-option-b" />
                                    </fo:table-cell>
                                    <fo:table-cell>
                                        <fo:block
                                            font-family="Helvetica"
                                            font-weight="normal"
                                            font-style="normal"
                                            font-size="7pt"
                                            line-height="8.4pt"
                                            color="#000000">
                                            <xsl:text>Opção B</xsl:text>
                                        </fo:block>
                                    </fo:table-cell>
                                </fo:table-row>
                            </fo:table-body>
                        </fo:table>
                    </fo:table-cell>
                </fo:table-row>
                <fo:table-row>
                    <fo:table-cell xsl:use-attribute-sets="cell" number-columns-spanned="3">
                        <fo:block
                            font-family="Helvetica"
                            font-weight="normal"
                            font-style="normal"
                            font-size="8pt"
                            line-height="9.6pt"
                            color="#000000">
                            <xsl:text>Documento fictício para testar tipografia, acentuação e posicionamento.</xsl:text>
                        </fo:block>
                        <fo:table table-layout="fixed" width="100%" border-collapse="collapse">
                            <fo:table-column column-width="24%" />
                            <fo:table-column column-width="56%" />
                            <fo:table-column column-width="20%" />
                            <fo:table-body>
                                <fo:table-row>
                                    <fo:table-cell>
                                        <fo:block
                                            font-family="Helvetica"
                                            font-weight="bold"
                                            font-style="normal"
                                            font-size="8pt"
                                            line-height="9.6pt"
                                            color="#000000">
                                            <xsl:text>Mixed bold label:</xsl:text>
                                        </fo:block>
                                    </fo:table-cell>
                                    <fo:table-cell>
                                        <fo:block
                                            font-family="Helvetica"
                                            font-weight="normal"
                                            font-style="normal"
                                            font-size="8pt"
                                            line-height="9.6pt"
                                            color="#000000">
                                            <xsl:text>normal value</xsl:text>
                                        </fo:block>
                                    </fo:table-cell>
                                    <fo:table-cell>
                                        <fo:block>
                                            <fo:external-graphic
                                                src="url('data:image/png;base64, iVBORw0KGgoAAAANSUhEUgAAAAwAAAAMCAIAAADZF8uwAAAACXBIWXMAAA7EAAAO xAGVKw4bAAAAEklEQVR4nGPYQgRgGFU0GBUBAHmlL9BIDSUuAAAAAElFTkSuQmCC')"
                                                content-width="20pt"
                                                content-height="20pt" />
                                        </fo:block>
                                    </fo:table-cell>
                                </fo:table-row>
                            </fo:table-body>
                        </fo:table>
                        <fo:block
                            font-family="Helvetica"
                            font-weight="normal"
                            font-style="italic"
                            font-size="8pt"
                            line-height="9.6pt"
                            color="#1a33b3">
                            <xsl:text>Ênfase em itálico</xsl:text>
                        </fo:block>
                    </fo:table-cell>
                </fo:table-row>
            </fo:table-body>
        </fo:table>
    </xsl:template>
</xsl:stylesheet>
