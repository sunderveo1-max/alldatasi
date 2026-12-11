sudo tee /etc/nginx/sites-available/alldatasi.com > /dev/null <<'EOF'
    server {
        listen 80;
        listen [::]:80;
        server_name alldatasi.com;
        return 301 https://www.alldatasi.com$request_uri;
    }
      
    server {
        listen 80;
        listen [::]:80;
        server_name www.alldatasi.com;
    
        root /home/nsunder/repos/alldatasi;
        index index.html;
        absolute_redirect off;
    
        location ~ /\. {
            deny all;   
            return 404; 
        }
        location ^~ /scripts/ {
            deny all;          
            return 404;        
        }
        location ~* ^/(README\.md|CNAME)$ {
            deny all;
            return 404;
        }
         
        location / {
            try_files $uri $uri/ =404;
        }
    }    
    EOF  
        
    setfacl -m u:www-data:x /home/nsunder
    sudo ln -sf /etc/nginx/sites-available/alldatasi.com /etc/nginx/sites-enabled/alldatasi.com
    sudo nginx -t && sudo systemctl reload nginx
       
