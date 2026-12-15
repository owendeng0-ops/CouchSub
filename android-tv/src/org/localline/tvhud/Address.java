package org.localline.tvhud;
final class Address {
    static boolean valid(String input) {
        if(input==null || !input.matches("[0-9]{1,3}(\\.[0-9]{1,3}){3}(:[0-9]{1,5})?"))return false;
        String[] parts=input.split(":");
        if(parts.length>1){
            int port=Integer.parseInt(parts[1]);
            if(port<1024 || port>65535)return false;
        }
        String[] fields=parts[0].split("\\.");
        int[] a=new int[4];for(int k=0;k<4;k++){a[k]=Integer.parseInt(fields[k]);if(a[k]>255 || !Integer.toString(a[k]).equals(fields[k]))return false;}
        return a[0]==10 || (a[0]==172 && a[1]>=16 && a[1]<=31) || (a[0]==192 && a[1]==168);
    }
    static String url(String input){
        if(!valid(input))throw new IllegalArgumentException();
        return "http://"+input+(input.contains(":")?"":":18765")+"/api/state";
    }
}
